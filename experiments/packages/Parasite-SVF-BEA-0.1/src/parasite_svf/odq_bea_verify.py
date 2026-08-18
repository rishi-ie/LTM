"""Independent ODQ-BEA compiler/topology reconstruction; no production functions are called."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict, deque
from dataclasses import replace

import numpy as np
from parasite_v1.contracts import digest as bea_digest

from .contracts import SourceEnvelope, bytes_digest, digest
from .odq import CoordinateManifest
from .odq_bea import (
    LIMITS,
    DimensionalAtom,
    DimensionalFieldGeneration,
    DimensionalRelation,
    DimensionalRequest,
    DimensionalRule,
    DimensionalSentence,
    DimensionalSource,
    UnifiedFieldProgram,
    UnifiedProjectionCertificate,
)


def _offsets(text: str) -> tuple[int, ...]:
    rows, total = [0], 0
    for character in text:
        total += len(character.encode("utf-8"))
        rows.append(total)
    return tuple(rows)


def _spans(text: str) -> tuple[tuple[int, int], ...]:
    rows, start, fenced, cursor = [], 0, False, 0
    while cursor < len(text):
        if text.startswith("```", cursor):
            fenced = not fenced
            cursor += 3
            continue
        terminal = (
            not fenced
            and text[cursor] in ".!?"
            and (cursor + 1 == len(text) or text[cursor + 1].isspace())
        )
        paragraph = not fenced and text.startswith("\n\n", cursor)
        if terminal or paragraph:
            end = cursor + int(terminal)
            left, right = start, end
            while left < right and text[left].isspace():
                left += 1
            while right > left and text[right - 1].isspace():
                right -= 1
            if left < right:
                rows.append((left, right))
            if paragraph:
                while cursor < len(text) and text[cursor] == "\n":
                    cursor += 1
                start = cursor
                continue
            start = end
        cursor += 1
    left, right = start, len(text)
    while left < right and text[left].isspace():
        left += 1
    while right > left and text[right - 1].isspace():
        right -= 1
    if left < right:
        rows.append((left, right))
    return tuple(rows)


def _features(text: str) -> tuple[str, ...]:
    value = f"^{' '.join(text.casefold().strip().rstrip('.!?').split())}$"
    return tuple(
        value[index : index + width]
        for width in (1, 2, 3)
        for index in range(len(value) - width + 1)
    )


class _Compiler:
    def __init__(self, manifest: CoordinateManifest, blob: bytes):
        if bytes_digest(blob) != manifest.weights_sha256:
            raise ValueError("VERIFY_WEIGHT_HASH")
        self.manifest = manifest
        self.index = {token: index + 1 for index, token in enumerate(manifest.vocabulary)}
        self.weights = np.frombuffer(blob, dtype="<f8").reshape(
            len(self.index) + 1, manifest.concept_count
        )

    def coordinate(self, phrase: str) -> int | None:
        row = np.zeros(len(self.index) + 1, dtype=np.float64)
        row[0] = 1.0
        for token in _features(phrase):
            if token in self.index:
                row[self.index[token]] += 1.0
        logits = row @ self.weights / self.manifest.temperature
        logits -= logits.max()
        values = np.exp(logits)
        values /= values.sum()
        chosen = int(values.argmax())
        return chosen if float(values[chosen]) >= self.manifest.threshold else None


def _parse(text: str, compiler: _Compiler):
    value = " ".join(text.casefold().strip().rstrip(".!?").split())
    patterns = (
        ("rule", re.fullmatch(r"every (.+) is (.+)", value)),
        ("rule", re.fullmatch(r"all (.+) entities are (.+)", value)),
        ("both", re.fullmatch(r"(.+) is both (.+) and (.+)", value)),
        ("negative", re.fullmatch(r"(.+) is not (.+)", value)),
        ("fact", re.fullmatch(r"(.+) is (.+)", value)),
        ("fact", re.fullmatch(r"(.+) counts as (.+)", value)),
    )
    found = next(((kind, item) for kind, item in patterns if item), None)
    if found is None:
        return (), (), (value,)
    kind, match = found
    groups = match.groups()
    if kind == "rule":
        left, right = compiler.coordinate(groups[0]), compiler.coordinate(groups[1])
        unknown = tuple(
            groups[index] for index, coordinate in enumerate((left, right)) if coordinate is None
        )
        return (), () if unknown else (DimensionalRule(int(left), int(right)),), unknown
    entity = groups[0]
    phrases = groups[1:] if kind == "both" else (groups[1],)
    coordinates = tuple(compiler.coordinate(item) for item in phrases)
    unknown = tuple(
        item for item, coordinate in zip(phrases, coordinates, strict=True) if coordinate is None
    )
    polarity = -1 if kind == "negative" else 1
    atoms = tuple(
        DimensionalAtom(
            entity, hashlib.sha256(entity.encode()).hexdigest(), int(coordinate), polarity
        )
        for coordinate in coordinates
        if coordinate is not None
    )
    return atoms, (), unknown


def _field(envelopes: tuple[SourceEnvelope, ...], compiler: _Compiler, expected):
    source_rows, sentences = [], []
    for source in sorted(envelopes, key=lambda item: item.source_id):
        text = source.source_bytes.decode("utf-8", errors="strict")
        offsets = _offsets(text)
        source_rows.append(
            DimensionalSource(
                source.source_id,
                source.source_sha256,
                source.source_group,
                source.authority,
                source.reality_id,
                source.scope_id,
                source.valid_from,
                source.valid_to,
            )
        )
        for start, end in _spans(text):
            sentence_text = text[start:end]
            atoms, rules, abstentions = _parse(sentence_text, compiler)
            sentence_id = digest(
                ("odq-bea-sentence/1", source.source_id, source.source_sha256, start, end)
            )
            trace = digest(("odq-bea-compile/1", sentence_id, atoms, rules, abstentions))
            sentences.append(
                DimensionalSentence(
                    sentence_id,
                    source.source_id,
                    sentence_text,
                    start,
                    end,
                    offsets[start],
                    offsets[end],
                    atoms,
                    rules,
                    abstentions,
                    trace,
                )
            )
    base = DimensionalFieldGeneration(
        "",
        expected.profile_sha256,
        compiler.manifest.manifest_sha256,
        compiler.manifest.weights_sha256,
        tuple(source_rows),
        tuple(sorted(sentences, key=lambda item: item.sentence_id)),
    )
    return replace(base, generation_sha256=digest(("odq-bea-field/1", base.payload())))


def _paths(field, left):
    graph = defaultdict(list)
    for sentence in field.sentences:
        for rule in sentence.rules:
            graph[rule.antecedent].append((rule.consequent, sentence.sentence_id))
    indegree = {
        node: 0
        for node in {item for edge in graph.items() for item in (edge[0], *(x[0] for x in edge[1]))}
    }
    for values in graph.values():
        for child, _ in values:
            indegree[child] += 1
    queue = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child, _ in graph.get(node, ()):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(indegree):
        raise ValueError("VERIFY_CYCLE")
    found = {
        (atom.entity, atom.coordinate, atom.polarity): (left.sentence_id,) for atom in left.atoms
    }
    pending = deque(sorted(found))
    while pending:
        entity, coordinate, polarity = pending.popleft()
        if polarity < 0:
            continue
        for consequent, sentence_id in sorted(graph.get(coordinate, ())):
            key = (entity, consequent, 1)
            candidate = (*found[(entity, coordinate, polarity)], sentence_id)
            if len(candidate) - 1 > LIMITS[4]:
                raise ValueError("VERIFY_DEPTH")
            if key not in found or candidate < found[key]:
                found[key] = candidate
                pending.append(key)
    return found


def _relations(field):
    rows = []
    for left in field.sentences:
        for right in field.sentences:
            if left.sentence_id == right.sentence_id:
                continue
            relation, proof, unknown = None, (), "NO_REGISTERED_DERIVATION"
            if left.abstentions or right.abstentions or not left.atoms or not right.atoms:
                unknown = "ABSTAINED_OR_RULE_ENDPOINT"
            elif set(left.atoms) == set(right.atoms):
                relation, proof, unknown = (
                    "same_meaning",
                    (left.sentence_id, right.sentence_id),
                    None,
                )
            else:
                paths = _paths(field, left)
                inverse = [
                    paths.get((atom.entity, atom.coordinate, -atom.polarity))
                    for atom in right.atoms
                ]
                support = [
                    paths.get((atom.entity, atom.coordinate, atom.polarity)) for atom in right.atoms
                ]
                if any(inverse):
                    path = min(item for item in inverse if item is not None)
                    relation, proof, unknown = (
                        "contradicts",
                        tuple(dict.fromkeys((*path, right.sentence_id))),
                        None,
                    )
                elif all(support):
                    proof = tuple(dict.fromkeys(item for path in support for item in path))
                    relation, proof, unknown = "entails", (*proof, right.sentence_id), None
            opposing = 0.0
            if relation == "entails" and any(
                DimensionalAtom(atom.entity, atom.entity_sha256, atom.coordinate, -atom.polarity)
                in set(sentence.atoms)
                for atom in right.atoms
                for sentence in field.sentences
                if sentence.sentence_id not in {left.sentence_id, right.sentence_id}
            ):
                opposing = 1.0
            trace = digest(
                (
                    "odq-bea-relation/1",
                    left.sentence_id,
                    right.sentence_id,
                    relation,
                    proof,
                    opposing,
                    unknown,
                )
            )
            rows.append(
                DimensionalRelation(
                    left.sentence_id,
                    right.sentence_id,
                    relation,
                    proof,
                    1.0 if relation else 0.0,
                    opposing,
                    unknown,
                    trace,
                )
            )
    return tuple(rows)


def verify_projection(
    envelopes: tuple[SourceEnvelope, ...],
    manifest: CoordinateManifest,
    weights: bytes,
    field: DimensionalFieldGeneration,
    request: DimensionalRequest,
    program: UnifiedFieldProgram,
    bea_field,
    bea_request,
) -> UnifiedProjectionCertificate:
    failures = []
    try:
        rebuilt_field = _field(envelopes, _Compiler(manifest, weights), field)
        rebuilt_relations = _relations(rebuilt_field)
        if rebuilt_field != field:
            failures.append("FIELD_RECONSTRUCTION_MISMATCH")
        if rebuilt_relations != program.relations:
            failures.append("RELATION_RECONSTRUCTION_MISMATCH")
    except (TypeError, ValueError) as exc:
        rebuilt_field, rebuilt_relations = field, ()
        failures.append(f"RECONSTRUCTION_FAILED:{exc}")
    if digest(("odq-bea-request/1", request.payload())) != request.request_sha256:
        failures.append("REQUEST_HASH_MISMATCH")
    if (request.field_sha256, request.profile_sha256) != (
        field.generation_sha256,
        field.profile_sha256,
    ):
        failures.append("REQUEST_PIN_MISMATCH")
    if digest(("odq-bea-program/1", program.payload())) != program.program_sha256:
        failures.append("PROGRAM_HASH_MISMATCH")
    if (program.field_sha256, program.request_sha256) != (
        field.generation_sha256,
        request.request_sha256,
    ):
        failures.append("PROGRAM_PIN_MISMATCH")
    if (
        program.pair_count != len(field.sentences) * (len(field.sentences) - 1)
        or len(program.relations) != program.pair_count
    ):
        failures.append("PAIR_COVERAGE_MISMATCH")
    if (
        bea_digest(bea_field.payload()) != bea_field.generation_sha256
        or bea_field.generation_sha256 != program.bea_field_sha256
    ):
        failures.append("BEA_FIELD_MISMATCH")
    if (
        bea_digest(bea_request.payload()) != bea_request.request_sha256
        or bea_request.request_sha256 != program.bea_request_sha256
    ):
        failures.append("BEA_REQUEST_MISMATCH")
    provenance = {item.provenance_id for item in bea_field.provenance}
    if any(item.provenance_id not in provenance for item in bea_field.factors):
        failures.append("FACTOR_PROVENANCE_MISMATCH")
    base = UnifiedProjectionCertificate(
        "",
        program.program_sha256,
        rebuilt_field.generation_sha256,
        digest(rebuilt_relations),
        not failures,
        tuple(sorted(set(failures))),
    )
    return replace(
        base, certificate_sha256=digest(("odq-bea-projection-certificate/1", base.payload()))
    )
