"""Total source-grounded vector compilation for the opt-in root-vector lane."""

from __future__ import annotations

import math
import os
import re
from dataclasses import replace
from pathlib import Path

import numpy as np

from topology_field_ir.codec import read_vector_sidecar, write_vector_sidecar

from .backend import DeterministicStructuralBackend
from .compiler import NaturalLanguageCompiler
from .contracts import (
    CandidateIR,
    EvidenceLedger,
    LatentCompilationArtifact,
    LatentIdentityCandidate,
    LatentMentionCandidate,
    LatentMumbrane,
    LatentMumbraneBundle,
    LatentRelationCandidate,
    LatentSlot,
    LatentVectorRef,
    LedgerEntry,
    RootIndex,
    SoftProjection,
    SourceEnvelope,
    SourceGrounding,
    SourceSegment,
    SpanHypothesis,
    VectorValidationCertificate,
    digest,
)
from .m3 import M3ProposalBackend
from .model import MiniLMEncoder


def _regions(text: str) -> tuple[tuple[int, int], ...]:
    """Stable line/sentence segmentation with exact, non-overlapping offsets."""
    output = []
    for line in re.finditer(r"[^\n]+", text):
        value = line.group()
        cursor = 0
        for match in re.finditer(r".+?(?:[.!?]+(?=\s|$)|$)", value):
            left, right = match.span()
            while left < right and value[left].isspace():
                left += 1
            while right > left and value[right - 1].isspace():
                right -= 1
            if left < right:
                output.append((line.start() + left, line.start() + right))
            cursor = match.end()
        if cursor < len(value) and value[cursor:].strip():
            left = cursor + len(value[cursor:]) - len(value[cursor:].lstrip())
            output.append((line.start() + left, line.end()))
    return tuple(output)


def _array(value) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value, dtype=np.float64)


def _normalized(value: np.ndarray) -> tuple[float, ...]:
    norm = float(np.linalg.norm(value))
    if not math.isfinite(norm) or norm <= 1e-12:
        raise ValueError("LATENT_VECTOR_ZERO_OR_NONFINITE")
    result = value / norm
    if not np.isfinite(result).all():
        raise ValueError("LATENT_VECTOR_NONFINITE")
    return tuple(float(item) for item in result)


def _token_bounds(offsets: tuple[tuple[int, int], ...], start: int, end: int) -> tuple[int, int]:
    indexes = [index for index, (left, right) in enumerate(offsets) if left < end and right > start]
    if not indexes:
        raise ValueError("TOKEN_ALIGNMENT_MISMATCH")
    return indexes[0], indexes[-1] + 1


def _grounding(source: SourceEnvelope, offsets, start: int, end: int) -> SourceGrounding:
    token_start, token_end = _token_bounds(offsets, start, end)
    segment = SourceSegment(start, end, token_start, token_end)
    text = source.text[start:end]
    return SourceGrounding(source.source_id, source.source_sha256, (segment,), text,
                           text.casefold(), source.text)


def _coverage(text: str, covered: tuple[tuple[int, int], ...]) -> tuple[tuple[int, int], ...]:
    opaque = []
    cursor = 0
    for start, end in sorted(covered):
        if cursor < start and text[cursor:start].strip():
            opaque.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < len(text) and text[cursor:].strip():
        opaque.append((cursor, len(text)))
    return tuple(opaque)


class _Candidates:
    def __init__(self, candidates: CandidateIR):
        self.candidates = candidates
        self.fingerprint = candidates.backend_fingerprint

    def build_candidates(self, *_args):
        return self.candidates


class RootVectorCompiler:
    revision = "root-vector-compiler/1"

    def __init__(self, *, root: RootIndex, encoder_model: str | Path,
                 artifact_root: str | Path, device: str = "cpu", encoder=None,
                 m3_backend: M3ProposalBackend | None = None,
                 m3_enrichment: str | None = None):
        if root.revision != "root-vector/1" or root.vector_policy is None:
            raise ValueError("ROOT_VECTOR_COMPILER_REQUIRED")
        self.root = root
        self.encoder = encoder or MiniLMEncoder(encoder_model, root.model_manifest_sha256)
        if self.encoder.dimension != root.vector_policy.dimension:
            raise ValueError("ROOT_VECTOR_DIMENSION_MISMATCH")
        self.artifact_root = Path(artifact_root)
        self.structural = DeterministicStructuralBackend()
        self.m3_enrichment = m3_enrichment or root.vector_policy.m3_enrichment
        if self.m3_enrichment not in {"disabled", "best_effort"}:
            raise ValueError("ROOT_VECTOR_M3_POLICY_INVALID")
        self.m3_backend = m3_backend
        if self.m3_enrichment == "best_effort" and self.m3_backend is None:
            self.m3_backend = M3ProposalBackend(self.artifact_root / "m3-cache")
        self.compiler_fingerprint = digest((self.revision, root.root_sha256,
                                            self.encoder.model_manifest_sha256,
                                            self.m3_enrichment))

    @staticmethod
    def _entry(stage: str, subject: str, decision: str, reason: str, **evidence) -> LedgerEntry:
        return LedgerEntry(stage, subject, decision, reason,
                           tuple((name, value) for name, value in sorted(evidence.items())))

    def _candidates(self, source: SourceEnvelope, encoding, context_nodes) -> tuple[CandidateIR, tuple[str, ...]]:
        spans, typed = self.structural.score_spans(source, encoding, self.root)
        edges = self.structural.score_relations(spans, typed, self.root)
        roles = self.structural.score_roles(edges, spans, typed, self.root)
        identities = self.structural.score_identity(spans, typed, self.root)
        diagnostics = ["LOCAL_VECTOR_BASE"]
        if self.m3_backend is not None:
            try:
                enriched = self.m3_backend.build_candidates(source, self.root, context_nodes)
                diagnostics.extend(self.m3_backend.last_diagnostics)
                spans = (*spans, *enriched.spans)
                typed = (*typed, *enriched.typed_spans)
                edges = (*edges, *enriched.edges)
                roles = (*roles, *enriched.roles)
                identities = (*identities, *enriched.identities)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                diagnostics.extend(("M3_BEST_EFFORT_FAILED", str(exc)))
        # Normalize model-local IDs to source grounding before de-duplication.
        span_map, canonical_spans = {}, {}
        vectors = _array(encoding.vectors)
        for item in spans:
            key = tuple((part.char_start, part.char_end) for part in item.grounding.segments)
            grounding = SourceGrounding(source.source_id, source.source_sha256, item.grounding.segments,
                                        "".join(source.text[a:b] for a, b in key),
                                        "".join(source.text[a:b] for a, b in key).casefold(), source.text)
            canonical_id = digest(("latent-span/1", source.source_sha256, key))
            rows = [vectors[part.token_start:part.token_end] for part in grounding.segments]
            vector = _normalized(np.concatenate(rows).mean(axis=0))
            span_map[item.hypothesis_id] = canonical_id
            canonical_spans[key] = SpanHypothesis(canonical_id, grounding, vector)
        typed_rows = {}
        for item in typed:
            if item.span_id not in span_map:
                continue
            span_id = span_map[item.span_id]
            row = replace(item, hypothesis_id=digest(("latent-type/1", span_id, item.type_name)),
                          span_id=span_id)
            key = (span_id, item.type_name)
            if key not in typed_rows or row.score.calibrated > typed_rows[key].score.calibrated:
                typed_rows[key] = row
        edge_map, edge_rows = {}, {}
        for item in edges:
            if item.source_span_id not in span_map or item.target_span_id not in span_map:
                continue
            left, right = span_map[item.source_span_id], span_map[item.target_span_id]
            edge_id = digest(("latent-edge/1", item.operator, left, right))
            edge_map[item.hypothesis_id] = edge_id
            row = replace(item, hypothesis_id=edge_id, source_span_id=left, target_span_id=right)
            key = (item.operator, left, right)
            if key not in edge_rows or row.score.calibrated > edge_rows[key].score.calibrated:
                edge_rows[key] = row
        role_rows = {}
        for item in roles:
            if item.operator_hypothesis_id not in edge_map or item.span_id not in span_map:
                continue
            edge_id, span_id = edge_map[item.operator_hypothesis_id], span_map[item.span_id]
            row = replace(item, hypothesis_id=digest(("latent-role/1", edge_id, item.role, span_id)),
                          operator_hypothesis_id=edge_id, span_id=span_id)
            key = (edge_id, item.role, span_id)
            if key not in role_rows or row.score.calibrated > role_rows[key].score.calibrated:
                role_rows[key] = row
        identity_rows = {}
        for item in identities:
            if item.left_span_id not in span_map or item.right_span_id not in span_map:
                continue
            left, right = sorted((span_map[item.left_span_id], span_map[item.right_span_id]))
            row = replace(item, hypothesis_id=digest(("latent-identity/1", left, right)),
                          left_span_id=left, right_span_id=right)
            key = (left, right)
            if key not in identity_rows or row.score.calibrated > identity_rows[key].score.calibrated:
                identity_rows[key] = row
        backend = digest((self.structural.fingerprint,
                          self.m3_backend.fingerprint if self.m3_backend else "disabled"))
        candidate = CandidateIR("candidate-ir/2", source.source_sha256, self.root.root_sha256,
                                backend, tuple(canonical_spans[key] for key in sorted(canonical_spans)),
                                tuple(typed_rows[key] for key in sorted(typed_rows)),
                                tuple(edge_rows[key] for key in sorted(edge_rows)),
                                tuple(role_rows[key] for key in sorted(role_rows)),
                                tuple(identity_rows[key] for key in sorted(identity_rows)),
                                persistence_intent=source.tier)
        return candidate, tuple(diagnostics)

    def compile(self, source: SourceEnvelope, *, context_nodes: tuple = ()) -> LatentCompilationArtifact:
        entries = []
        try:
            if not source.text.strip():
                raise ValueError("SOURCE_EMPTY")
            encoding = self.encoder.encode(source, self.root)
            entries.append(self._entry("encode", source.source_id, "accepted", "local-vector-encoded",
                                       tokens=len(encoding.token_ids), windows=encoding.window_count))
            candidates, diagnostics = self._candidates(source, encoding, context_nodes)
            entries.append(self._entry("enrichment", source.source_id, "sealed", "soft-candidates",
                                       diagnostics=diagnostics, candidate_fingerprint=candidates.fingerprint))
            regions = _regions(source.text)
            if not regions:
                raise ValueError("SOURCE_EMPTY")
            matrix = _array(encoding.vectors)
            rows, row_keys = [], []
            region_data = []
            spans = {item.hypothesis_id: item for item in candidates.spans}
            typed_by_span = {}
            for item in candidates.typed_spans:
                typed_by_span.setdefault(item.span_id, []).append(item)
            for ordinal, (start, end) in enumerate(regions):
                grounding = _grounding(source, encoding.offsets, start, end)
                carrier = _normalized(matrix[grounding.segments[0].token_start:
                                             grounding.segments[0].token_end].mean(axis=0))
                carrier_row = len(rows)
                rows.append(carrier)
                row_keys.append(("carrier", ordinal, start, end))
                contained = [item for item in spans.values() if all(
                    start <= part.char_start and part.char_end <= end for part in item.grounding.segments)]
                contained.sort(key=lambda item: (item.grounding.segments[0].char_start,
                                                 item.grounding.segments[-1].char_end,
                                                 item.hypothesis_id))
                contained = contained[:max(0, self.root.vector_policy.maximum_slots_per_mumbrane - 1)]
                slot_rows = []
                for item in contained:
                    row = len(rows)
                    rows.append(item.vector)
                    row_keys.append(("slot", item.hypothesis_id))
                    slot_rows.append((item, row))
                region_data.append((ordinal, grounding, carrier_row, tuple(slot_rows)))
            vector_key = digest(("latent-vector-sidecar/1", source.source_sha256,
                                 self.root.root_sha256, self.encoder.model_manifest_sha256,
                                 tuple(row_keys)))
            target = self.artifact_root / source.source_sha256 / vector_key / "vectors.f32"
            temporary = target.with_suffix(".tmp")
            sidecar_sha, row_hashes = write_vector_sidecar(temporary, rows, self.encoder.dimension)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temporary, target)
            refs = tuple(LatentVectorRef(digest(("latent-vector/1", vector_key, index)),
                                         self.root.vector_policy.space_id, sidecar_sha, index,
                                         row_hashes[index], self.encoder.dimension)
                         for index in range(len(rows)))
            mumbranes, slot_to_mumbrane = [], {}
            for ordinal, grounding, carrier_row, slot_rows in region_data:
                mumbrane_id = digest(("latent-mumbrane/1", source.source_sha256,
                                      tuple(grounding.segments), self.root.root_sha256,
                                      self.encoder.model_manifest_sha256))
                carrier_slot_id = digest(("latent-slot/1", mumbrane_id, "carrier"))
                slots = [LatentSlot(carrier_slot_id, grounding, refs[carrier_row], ())]
                mentions = []
                for span, row in slot_rows:
                    projections = tuple(sorted((SoftProjection("type", item.type_name,
                                                               item.score.calibrated,
                                                               span.grounding.segments)
                                                for item in typed_by_span.get(span.hypothesis_id, ())),
                                               key=lambda item: (item.family, item.label)))
                    slot_id = digest(("latent-slot/1", mumbrane_id,
                                      tuple(span.grounding.segments)))
                    slots.append(LatentSlot(slot_id, span.grounding, refs[row], projections))
                    mentions.append(LatentMentionCandidate(digest(("latent-mention/1", slot_id)),
                                                            span.grounding, refs[row], projections))
                    slot_to_mumbrane[span.hypothesis_id] = (mumbrane_id, slot_id)
                text = grounding.text.casefold()
                controls = []
                if "polarity" in self.root.contexts:
                    controls.append(SoftProjection("control", "polarity:negative" if re.search(
                        r"\b(?:no|not|never)\b", text) else "polarity:positive", 1.0,
                        grounding.segments))
                if "modality" in self.root.contexts:
                    modal = "possible" if re.search(r"\b(?:may|might|could|possibly)\b", text) else "asserted"
                    controls.append(SoftProjection("control", f"modality:{modal}", 1.0,
                                                   grounding.segments))
                controls.append(SoftProjection("control", "speech_act:question" if grounding.text.rstrip().endswith("?")
                                               else "speech_act:statement", 1.0, grounding.segments))
                opaque = not any(slot.projections for slot in slots)
                authority = tuple(sorted({"tier": source.tier, "tenant_id": source.tenant_id,
                                          "reality_id": source.reality_id,
                                          "session_id": source.session_id,
                                          "scope_id": source.scope_id,
                                          "source_id": source.source_id,
                                          "authority": source.authority}.items()))
                mumbranes.append(LatentMumbrane("latent-mumbrane/1", mumbrane_id, ordinal,
                                                grounding, refs[carrier_row], refs[carrier_row],
                                                tuple(slots), tuple(mentions), tuple(controls),
                                                authority, opaque))
            role_by_edge = {}
            for role in candidates.roles:
                role_by_edge.setdefault(role.operator_hypothesis_id, []).append(role)
            relation_rows = []
            for edge in candidates.edges:
                if edge.source_span_id not in slot_to_mumbrane or edge.target_span_id not in slot_to_mumbrane:
                    continue
                left_m, left_s = slot_to_mumbrane[edge.source_span_id]
                right_m, right_s = slot_to_mumbrane[edge.target_span_id]
                bindings = tuple(sorted((role.role, slot_to_mumbrane[role.span_id][1])
                                        for role in role_by_edge.get(edge.hypothesis_id, ())
                                        if role.span_id in slot_to_mumbrane))
                evidence = (*spans[edge.source_span_id].grounding.segments,
                            *spans[edge.target_span_id].grounding.segments)
                relation_rows.append(LatentRelationCandidate(edge.hypothesis_id, edge.operator,
                                                              left_m, left_s, right_m, right_s,
                                                              edge.score.calibrated, bindings,
                                                              tuple(sorted(set(evidence)))))
            identity_rows = []
            for item in candidates.identities:
                if item.left_span_id in slot_to_mumbrane and item.right_span_id in slot_to_mumbrane:
                    identity_rows.append(LatentIdentityCandidate(item.hypothesis_id,
                                                                 slot_to_mumbrane[item.left_span_id][1],
                                                                 slot_to_mumbrane[item.right_span_id][1],
                                                                 item.score.calibrated))
            semantic_covered = tuple((part.char_start, part.char_end) for mumbrane in mumbranes
                                     for slot in mumbrane.slots[1:] for part in slot.grounding.segments)
            opaque = _coverage(source.text, semantic_covered)
            covered = (*semantic_covered, *opaque)
            if any(not character.isspace() and not any(start <= index < end for start, end in covered)
                   for index, character in enumerate(source.text)):
                raise ValueError("LATENT_SOURCE_COVERAGE_INCOMPLETE")
            manifest_sha = digest(("latent-manifest/1", source.source_sha256, self.root.root_sha256,
                                   self.encoder.model_manifest_sha256, candidates.backend_fingerprint,
                                   sidecar_sha, row_hashes, regions, opaque))
            bundle = LatentMumbraneBundle("latent-mumbrane-bundle/1", source.source_sha256,
                                         self.root.root_sha256, self.encoder.model_manifest_sha256,
                                         candidates.backend_fingerprint, tuple(mumbranes),
                                         tuple(sorted(relation_rows, key=lambda item: item.candidate_id)),
                                         tuple(sorted(identity_rows, key=lambda item: item.candidate_id)),
                                         opaque, sidecar_sha, manifest_sha)
            for ref in refs:
                row = read_vector_sidecar(target, sidecar_sha, ref.row_index, ref.row_sha256)
                if len(row) != ref.dimension or not math.isclose(
                    math.sqrt(sum(value * value for value in row)), 1.0,
                    rel_tol=1e-5, abs_tol=1e-5
                ):
                    raise ValueError("LATENT_VECTOR_VALIDATION_FAILED")
            checks = ("source-grounding", "complete-coverage", "finite-normalized-vectors",
                      "sidecar-and-row-hashes", "root-vocabulary", "canonical-identities")
            certificate = VectorValidationCertificate("vector-validation-certificate/1",
                                                       source.source_sha256, self.root.root_sha256,
                                                       bundle.fingerprint, sidecar_sha, checks, True)
            entries.append(self._entry("validate", certificate.fingerprint, "certified",
                                       "vector-evidence-valid", checks=checks,
                                       mumbranes=len(mumbranes), vectors=len(refs)))
            ledger = EvidenceLedger("evidence-ledger/3", source.source_sha256,
                                    self.root.root_sha256, candidates.backend_fingerprint,
                                    tuple(entries))
            symbolic = None
            if self.root.vector_policy.hard_projection:
                symbolic = NaturalLanguageCompiler(root=self.root,
                                                   backend=_Candidates(candidates)).compile(source)
            return LatentCompilationArtifact("latent-compilation-artifact/1", "compiled",
                                             source.source_sha256, self.root.root_sha256,
                                             self.compiler_fingerprint, candidates.backend_fingerprint,
                                             bundle, certificate, ledger, symbolic, (), str(target))
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            entries.append(self._entry("vector-compiler", source.source_id, "failed",
                                       type(exc).__name__, code=str(exc)))
            ledger = EvidenceLedger("evidence-ledger/3", source.source_sha256,
                                    self.root.root_sha256, self.compiler_fingerprint,
                                    tuple(entries))
            disposition = "resource_exhausted" if "LIMIT" in str(exc) else (
                "backend_failure" if "MODEL" in str(exc) or "ENCOD" in str(exc) else "quarantined")
            return LatentCompilationArtifact("latent-compilation-artifact/1", disposition,
                                             source.source_sha256, self.root.root_sha256,
                                             self.compiler_fingerprint, self.compiler_fingerprint,
                                             None, None, ledger, None, (str(exc),), "")


__all__ = ["RootVectorCompiler"]
