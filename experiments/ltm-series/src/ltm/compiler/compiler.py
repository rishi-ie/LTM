"""Authoritative Root-conditioned compilation pipeline."""

from __future__ import annotations

from pathlib import Path

from .backend import CompositeBackend, DeterministicStructuralBackend
from .contracts import (
    CandidateIR,
    CompilationArtifact,
    EvidenceLedger,
    LedgerEntry,
    RootIndex,
    SourceEnvelope,
    digest,
    plain,
)
from .decoder import BoundedExactDecoder
from .materialize import MaterializedTopology, RootValidator, fallback_carrier, materialize
from .model import LearnedAttentionBackend


class NaturalLanguageCompiler:
    revision = "root-conditioned-compiler/2"

    def __init__(self, *, root: RootIndex, encoder_model: str | Path | None = None,
                 checkpoint: str | Path | None = None, device: str = "cpu", backend=None,
                 decoder=None):
        self.root = root
        if backend is None:
            if encoder_model is not None and checkpoint is not None:
                learned = LearnedAttentionBackend(encoder_model, checkpoint,
                                                   root.model_manifest_sha256, device=device)
                backend = CompositeBackend(DeterministicStructuralBackend(), learned) if root.revision == "root-attention/3" else learned
            else:
                backend = DeterministicStructuralBackend()
        self.backend = backend
        self.decoder = decoder or BoundedExactDecoder()
        self.validator = RootValidator()
        self.compiler_fingerprint = digest((self.revision, self.decoder.fingerprint,
                                            self.validator.revision))

    @staticmethod
    def _entry(stage, subject, decision, reason, **evidence):
        return LedgerEntry(stage, subject, decision, reason,
                           tuple((name, plain(value)) for name, value in sorted(evidence.items())))

    def _failure(self, source: SourceEnvelope, disposition: str, code: str,
                 entries=()) -> CompilationArtifact:
        ledger = EvidenceLedger("evidence-ledger/2", source.source_sha256, self.root.root_sha256,
                                self.backend.fingerprint, tuple(entries))
        return CompilationArtifact("compilation-artifact/2", disposition, "", source.source_sha256,
                                   self.root.root_sha256, self.compiler_fingerprint,
                                   self.backend.fingerprint, (), (), (), (), (), (), (), (), (code,),
                                   ledger=ledger)

    def compile(self, envelope: SourceEnvelope, *, context_nodes: tuple = ()) -> CompilationArtifact:
        entries = []
        stage = "encode"
        try:
            if hasattr(self.backend, "build_candidates"):
                stage = "evidence"
                candidates = self.backend.build_candidates(envelope, self.root, context_nodes)
                retained_spans, retained_typed = candidates.spans, candidates.typed_spans
                edges, roles, identities = candidates.edges, candidates.roles, candidates.identities
                entries.append(self._entry("m3-proposal", envelope.source_id, "received",
                                           "direct-candidate-provider",
                                           diagnostics=getattr(self.backend, "last_diagnostics", ()),
                                           usage=getattr(self.backend, "last_usage", {}),
                                           context_nodes_available=len(context_nodes)))
            else:
                encoding = self.backend.encode(envelope, self.root)
                entries.append(self._entry("encode", envelope.source_id, "accepted", "source-encoded",
                                           backend=self.backend.fingerprint,
                                           context_nodes_available=len(context_nodes)))
                stage = "evidence"
                spans, all_typed = self.backend.score_spans(envelope, encoding, self.root)
                available_span_ids = {item.hypothesis_id for item in spans}
                retained_typed = tuple(item for item in all_typed if item.span_id in available_span_ids)
                retained_span_ids = {item.span_id for item in retained_typed}
                retained_spans = tuple(item for item in spans if item.hypothesis_id in retained_span_ids)
                all_edges = self.backend.score_relations(retained_spans, retained_typed, self.root)
                edges = tuple(all_edges)
                all_roles = self.backend.score_roles(edges, retained_spans, retained_typed, self.root)
                roles = tuple(all_roles)
                all_identities = self.backend.score_identity(retained_spans, retained_typed, self.root)
                identities = tuple(all_identities)
                candidates = CandidateIR("candidate-ir/2", envelope.source_sha256,
                                         self.root.root_sha256, self.backend.fingerprint,
                                         retained_spans, retained_typed, edges, roles, identities)
            for item in retained_typed:
                entries.append(self._entry("span", item.hypothesis_id, "available",
                                           "root-threshold" if item.score.passes else "below-root-threshold",
                                           type=item.type_name, score=item.score))
            for stage, rows in (("edge", edges), ("role", roles), ("identity", identities)):
                for item in rows:
                    entries.append(self._entry(stage, item.hypothesis_id,
                                               "available",
                                               "root-threshold" if item.score.passes else "below-root-threshold",
                                               score=item.score))
            entries.append(self._entry("candidate-ir", candidates.fingerprint, "sealed",
                                       "canonical-candidate-universe", spans=len(retained_spans),
                                       typed_spans=len(retained_typed), edges=len(edges), roles=len(roles),
                                       identities=len(identities)))
            stage = "decode"
            decoded = self.decoder.decode(candidates, self.root)
            entries.append(self._entry("decode", digest(decoded),
                                       "proven" if decoded.complete else "incomplete",
                                       "exact-search-complete" if decoded.complete else "resource-bound",
                                       score=decoded.score, visited_states=decoded.visited_states,
                                       selected_types=decoded.typed_span_ids,
                                       selected_edges=decoded.edge_ids,
                                       selected_roles=decoded.role_ids,
                                       selected_identities=decoded.identity_ids))
            selections = (("typed-span", candidates.typed_spans, set(decoded.typed_span_ids)),
                          ("edge", candidates.edges, set(decoded.edge_ids)),
                          ("role", candidates.roles, set(decoded.role_ids)),
                          ("identity", candidates.identities, set(decoded.identity_ids)))
            for family, rows, selected_ids in selections:
                for item in rows:
                    entries.append(self._entry("decode-decision", item.hypothesis_id,
                                               ("selected" if item.hypothesis_id in selected_ids else "rejected")
                                               if decoded.complete else "provisional",
                                               ("optimal-root-valid-graph" if item.hypothesis_id in selected_ids
                                                else "not-in-optimal-root-valid-graph")
                                               if decoded.complete else "search-bound-before-proof",
                                               family=family))
            if not decoded.complete:
                return self._failure(envelope, "resource_exhausted",
                                     "DECODER_STATE_LIMIT_EXCEEDED", entries)
            if not decoded.typed_span_ids and self.root.revision not in {"root-attention/3", "root-vector/1"}:
                return self._failure(envelope, "clarification_required",
                                     decoded.unresolved[0] if decoded.unresolved else "NO_AUTHORIZED_TOPOLOGY", entries)
            stage = "materialize"
            topology = materialize(envelope, self.root, candidates, decoded) if decoded.typed_span_ids else fallback_carrier(envelope, self.root)
            if topology.opaque_spans:
                entries.append(self._entry("materialize", envelope.source_id, "opaque",
                                           "unresolved-source-regions", spans=topology.opaque_spans,
                                           policy=self.root.constraints.unknown_policy))
            if topology.opaque_spans and self.root.constraints.unknown_policy == "reject":
                entries.append(self._entry("unknown-policy", envelope.source_id, "rejected",
                                           "opaque-source-forbidden", spans=topology.opaque_spans))
                return self._failure(envelope, "clarification_required", "OPAQUE_SOURCE_FORBIDDEN", entries)
            stage = "validate"
            selected = {item.hypothesis_id: item for rows in (candidates.typed_spans, candidates.edges, candidates.roles, candidates.identities) for item in rows}
            selected_ids = (*decoded.typed_span_ids, *decoded.edge_ids, *decoded.role_ids, *decoded.identity_ids)
            authority_ok = (bool(selected_ids) and not candidates.ambiguities and
                            all(selected[item].score.passes for item in selected_ids))
            persistent = self._persistent_projection(envelope, topology) if authority_ok else MaterializedTopology((), (), topology.opaque_spans)
            if persistent.nodes and hasattr(self.backend, "build_candidates"):
                persistence_confidence = min(selected[item].score.calibrated for item in selected_ids)
                persistence_ok = (candidates.persistence_intent == envelope.tier and
                                  persistence_confidence >= self.root.scores.threshold("persistence"))
                if not persistence_ok:
                    authority_ok = False
                    persistent = MaterializedTopology((), (), topology.opaque_spans)
            certificate = self.validator.validate(self.root, candidates, decoded, topology, persistent)
            for material_id, evidence_ids in topology.evidence_links:
                entries.append(self._entry("materialize", material_id, "linked", "evidence-reference",
                                           evidence_ids=evidence_ids))
            entries.append(self._entry("validate", certificate.fingerprint, "certified",
                                       "independent-root-validation", checks=certificate.checks,
                                       persistent_fingerprint=persistent.fingerprint))
            ledger = EvidenceLedger("evidence-ledger/2", envelope.source_sha256,
                                    self.root.root_sha256, self.backend.fingerprint, tuple(entries))
            disposition = ("accepted_closed_subset" if topology.opaque_spans and self.root.constraints.unknown_policy == "opaque" else "accepted") if authority_ok else "provisional"
            request_nodes = topology.nodes if envelope.tier == "request" else ()
            request_relations = topology.relations if envelope.tier == "request" else ()
            transaction_id = digest(("compilation-transaction/2", envelope.source_sha256,
                                     self.root.root_sha256, self.compiler_fingerprint,
                                     topology.fingerprint, persistent.fingerprint, ledger.fingerprint))
            return CompilationArtifact("compilation-artifact/2", disposition, transaction_id,
                                       envelope.source_sha256, self.root.root_sha256,
                                       self.compiler_fingerprint, self.backend.fingerprint,
                                       topology.nodes, topology.relations, request_nodes,
                                       request_relations, persistent.nodes, persistent.relations,
                                       topology.opaque_spans, decoded.unresolved, (), candidates.fingerprint,
                                       topology.fingerprint, persistent.fingerprint, ledger, certificate)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            entries.append(self._entry("compiler", envelope.source_id, "failed", type(exc).__name__,
                                       code=str(exc)))
            disposition = "backend_failure" if stage in {"encode", "evidence"} else "quarantined"
            return self._failure(envelope, disposition, str(exc), entries)

    def _persistent_projection(self, envelope: SourceEnvelope,
                               topology: MaterializedTopology) -> MaterializedTopology:
        kinds = self.root.persistent_kinds(envelope.tier)
        nodes = tuple(node for node in topology.nodes if node.kind.value in kinds)
        node_ids = {node.node_id for node in nodes}
        relations = tuple(relation for relation in topology.relations
                          if all(argument.node_id in node_ids for argument in relation.arguments))
        referenced = {argument.node_id for relation in relations for argument in relation.arguments}
        required_types = {type_name for type_name, _ in self.root.constraints.required_operators}
        closed_nodes = tuple(node for node in nodes
                             if node.kind.value not in required_types or node.node_id in referenced)
        closed_ids = {node.node_id for node in closed_nodes}
        closed_relations = tuple(relation for relation in relations
                                 if all(argument.node_id in closed_ids for argument in relation.arguments))
        material_ids = {item.node_id for item in closed_nodes} | {item.relation_id for item in closed_relations}
        links = tuple(item for item in topology.evidence_links if item[0] in material_ids)
        return MaterializedTopology(closed_nodes, closed_relations, topology.opaque_spans, links)
