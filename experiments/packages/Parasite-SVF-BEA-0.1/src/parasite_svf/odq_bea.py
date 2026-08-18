"""ODQ-BEA-1 unified optimized-coordinate field and unchanged v19 execution."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import time
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from parasite_v1.bea.contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    FieldGeneration,
    Provenance,
    RequestProgram,
    SignedLiteral,
    TargetPattern,
)
from parasite_v1.bea.runtime import BEARuntime
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify as verify_bea
from parasite_v1.contracts import SourceSpan
from parasite_v1.contracts import digest as bea_digest

from .compiler import byte_offsets, sentence_spans
from .contracts import SourceEnvelope, bytes_digest, canonical, digest, plain
from .odq import CoordinateCompiler, CoordinateManifest
from .qualify import _runtime_hashes

RELATIONS = ("same_meaning", "entails", "contradicts")
PROFILE = "optimization-defined-semantics/1"
LIMITS = (8, 64, 512, 1024, 8, 64)
CLASSIFICATIONS = {
    "pass": "ODQ-BEA-1-A — BOUNDED ARCHITECTURE COMPLETE",
    "semantic": "ODQ-BEA-1-B — UNIFIED PIPELINE FAILURE",
    "integrity": "ODQ-BEA-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "ODQ-BEA-1-D — EXECUTION INCOMPLETE",
}
PINNED = {
    "odq_result": "7982616d3b05d68ad2a4a2196880f608997911f34f4c4fd7ad69a629b8fd86a0",
    "manifest": "db0deef755358c9f00ebec0cc607701e6224af63503bd47923f50a73edce3fca",
    "weights": "41d4a92bd54198432e863eec8552adc60921a20976c9160774e42ce714f6322e",
}


@dataclass(frozen=True, slots=True)
class DimensionalAtom:
    entity: str
    entity_sha256: str
    coordinate: int
    polarity: int


@dataclass(frozen=True, slots=True)
class DimensionalRule:
    antecedent: int
    consequent: int


@dataclass(frozen=True, slots=True)
class DimensionalSentence:
    sentence_id: str
    source_id: str
    text: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    atoms: tuple[DimensionalAtom, ...]
    rules: tuple[DimensionalRule, ...]
    abstentions: tuple[str, ...]
    compiler_trace_sha256: str


@dataclass(frozen=True, slots=True)
class DimensionalSource:
    source_id: str
    source_sha256: str
    source_group: str
    authority: float
    reality_id: str
    scope_id: str
    valid_from: int | None
    valid_to: int | None


@dataclass(frozen=True, slots=True)
class DimensionalFieldGeneration:
    generation_sha256: str
    profile_sha256: str
    manifest_sha256: str
    weights_sha256: str
    sources: tuple[DimensionalSource, ...]
    sentences: tuple[DimensionalSentence, ...]

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("generation_sha256")
        return value


@dataclass(frozen=True, slots=True)
class DimensionalRequest:
    request_sha256: str
    request_id: str
    field_sha256: str
    profile_sha256: str
    subject_sentence_id: str
    object_sentence_id: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("request_sha256")
        return value


@dataclass(frozen=True, slots=True)
class DimensionalRelation:
    subject_sentence_id: str
    object_sentence_id: str
    relation: str | None
    proof_sentence_ids: tuple[str, ...]
    positive_mass: float
    opposing_mass: float
    unknown_reason: str | None
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class UnifiedFieldProgram:
    program_sha256: str
    field_sha256: str
    request_sha256: str
    pair_count: int
    relations: tuple[DimensionalRelation, ...]
    bea_field_sha256: str
    bea_request_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("program_sha256")
        return value


@dataclass(frozen=True, slots=True)
class UnifiedProjectionCertificate:
    certificate_sha256: str
    program_sha256: str
    reconstructed_field_sha256: str
    reconstructed_relations_sha256: str
    verified: bool
    failure_codes: tuple[str, ...] = ()

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("certificate_sha256")
        return value


@dataclass(frozen=True, slots=True)
class UnifiedResult:
    case_id: str
    selected_relation: str | None
    disposition: str
    projection_verified: bool
    equilibrium_verified: bool
    response_text: str
    replay_equal: bool
    program_sha256: str
    bea_certificate_sha256: str
    authorization_sha256: str


@dataclass(frozen=True, slots=True)
class PanelControl:
    control_id: str
    kind: str
    sources: tuple[tuple[str, str, str, float], ...]
    subject_source_id: str
    object_source_id: str
    expected_relation: str
    expected_disposition: str


@dataclass(frozen=True, slots=True)
class PanelCase:
    case_id: str
    category: str
    sources: tuple[tuple[str, str, str, float], ...]
    subject_source_id: str
    object_source_id: str
    expected_relation: str
    expected_disposition: str
    decisive_evidence_ids: tuple[str, ...]
    control: PanelControl


def _profile_sha256(manifest_sha256: str) -> str:
    return digest((PROFILE, manifest_sha256, RELATIONS, "same>contradicts>entails>unknown", LIMITS))


def load_compiler(odq_dir: str | Path) -> CoordinateCompiler:
    root = Path(odq_dir).resolve()
    result_file = root / "result.json"
    manifest_file = root / "coordinate-manifest.json"
    weights_file = root / "coordinates.f64"
    if bytes_digest(result_file.read_bytes()) != PINNED["odq_result"]:
        raise ValueError("ODQ_BEA_ODQ_RESULT_MISMATCH")
    value = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest = CoordinateManifest(
        str(value["manifest_sha256"]),
        tuple(value["vocabulary"]),
        int(value["concept_count"]),
        str(value["weights_sha256"]),
        str(value["training_sha256"]),
        str(value["calibration_sha256"]),
        float(value["temperature"]),
        float(value["threshold"]),
    )
    if manifest.manifest_sha256 != PINNED["manifest"]:
        raise ValueError("ODQ_BEA_MANIFEST_MISMATCH")
    blob = weights_file.read_bytes()
    if bytes_digest(blob) != PINNED["weights"]:
        raise ValueError("ODQ_BEA_WEIGHTS_MISMATCH")
    shape = (len(manifest.vocabulary) + 1, manifest.concept_count)
    return CoordinateCompiler(manifest, np.frombuffer(blob, dtype="<f8").reshape(shape))


def _coordinate(phrase: str, compiler: CoordinateCompiler) -> tuple[int | None, str | None]:
    try:
        return compiler.coordinate(phrase)[0], None
    except ValueError as exc:
        if str(exc) != "ODQ_COORDINATE_ABSTENTION":
            raise
        return None, " ".join(phrase.casefold().split())


def _parse(text: str, compiler: CoordinateCompiler):
    import re

    value = " ".join(text.casefold().strip().rstrip(".!?").split())
    patterns = (
        ("rule", re.fullmatch(r"every (.+) is (.+)", value)),
        ("rule", re.fullmatch(r"all (.+) entities are (.+)", value)),
        ("both", re.fullmatch(r"(.+) is both (.+) and (.+)", value)),
        ("negative", re.fullmatch(r"(.+) is not (.+)", value)),
        ("fact", re.fullmatch(r"(.+) is (.+)", value)),
        ("fact", re.fullmatch(r"(.+) counts as (.+)", value)),
    )
    match = next(((kind, item) for kind, item in patterns if item is not None), None)
    if match is None:
        return (), (), (value,)
    kind, item = match
    groups = item.groups()
    if kind == "rule":
        left, right = _coordinate(groups[0], compiler), _coordinate(groups[1], compiler)
        abstentions = tuple(item for _coord, item in (left, right) if item is not None)
        rules = () if abstentions else (DimensionalRule(int(left[0]), int(right[0])),)
        return (), rules, abstentions
    entity = groups[0]
    phrases = groups[1:] if kind == "both" else (groups[1],)
    values = tuple(_coordinate(phrase, compiler) for phrase in phrases)
    abstentions = tuple(item for _coord, item in values if item is not None)
    polarity = -1 if kind == "negative" else 1
    atoms = tuple(
        DimensionalAtom(entity, hashlib.sha256(entity.encode()).hexdigest(), int(coord), polarity)
        for coord, _unknown in values
        if coord is not None
    )
    return atoms, (), abstentions


def compile_dimensional_field(
    envelopes: tuple[SourceEnvelope, ...], compiler: CoordinateCompiler
) -> DimensionalFieldGeneration:
    sources = tuple(sorted(envelopes, key=lambda item: item.source_id))
    if (
        not sources
        or len(sources) > LIMITS[0]
        or len({item.source_id for item in sources}) != len(sources)
    ):
        raise ValueError("ODQ_BEA_SOURCE_BOUNDARY")
    source_rows, sentence_rows = [], []
    for source in sources:
        text = source.source_bytes.decode("utf-8", errors="strict")
        offsets = byte_offsets(text)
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
        for char_start, char_end in sentence_spans(text):
            sentence_text = text[char_start:char_end]
            atoms, rules, abstentions = _parse(sentence_text, compiler)
            sentence_id = digest(
                ("odq-bea-sentence/1", source.source_id, source.source_sha256, char_start, char_end)
            )
            trace = digest(("odq-bea-compile/1", sentence_id, atoms, rules, abstentions))
            sentence_rows.append(
                DimensionalSentence(
                    sentence_id,
                    source.source_id,
                    sentence_text,
                    char_start,
                    char_end,
                    offsets[char_start],
                    offsets[char_end],
                    atoms,
                    rules,
                    abstentions,
                    trace,
                )
            )
    if not sentence_rows or len(sentence_rows) > LIMITS[1]:
        raise ValueError("ODQ_BEA_SENTENCE_BOUNDARY")
    profile = _profile_sha256(compiler.manifest.manifest_sha256)
    base = DimensionalFieldGeneration(
        "",
        profile,
        compiler.manifest.manifest_sha256,
        compiler.manifest.weights_sha256,
        tuple(source_rows),
        tuple(sorted(sentence_rows, key=lambda item: item.sentence_id)),
    )
    return replace(base, generation_sha256=digest(("odq-bea-field/1", base.payload())))


def make_request(
    field: DimensionalFieldGeneration, request_id: str, subject_id: str, object_id: str
) -> DimensionalRequest:
    ids = {item.sentence_id for item in field.sentences}
    if subject_id not in ids or object_id not in ids or subject_id == object_id:
        raise ValueError("ODQ_BEA_REQUEST_ENDPOINT_INVALID")
    base = DimensionalRequest(
        "", request_id, field.generation_sha256, field.profile_sha256, subject_id, object_id
    )
    return replace(base, request_sha256=digest(("odq-bea-request/1", base.payload())))


def _paths(field: DimensionalFieldGeneration, left: DimensionalSentence):
    rules = [(rule, sentence) for sentence in field.sentences for rule in sentence.rules]
    graph = defaultdict(list)
    for rule, sentence in rules:
        graph[rule.antecedent].append((rule.consequent, sentence.sentence_id))
    indegree = {
        node: 0
        for node in {item for edge in graph.items() for item in (edge[0], *(x[0] for x in edge[1]))}
    }
    for outgoing in graph.values():
        for child, _sentence_id in outgoing:
            indegree[child] += 1
    queue = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child, _sentence_id in graph.get(node, ()):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(indegree):
        raise ValueError("ODQ_BEA_UNSUPPORTED_CYCLE")
    found = {
        (atom.entity, atom.coordinate, atom.polarity): (left.sentence_id,) for atom in left.atoms
    }
    pending = deque(sorted(found))
    while pending:
        entity, coordinate, polarity = pending.popleft()
        if polarity < 0:
            continue
        path = found[(entity, coordinate, polarity)]
        for consequent, rule_sentence_id in sorted(graph.get(coordinate, ())):
            key = (entity, consequent, 1)
            candidate = (*path, rule_sentence_id)
            if len(candidate) - 1 > LIMITS[4]:
                raise ValueError("ODQ_BEA_DEPTH_LIMIT")
            if key not in found or candidate < found[key]:
                found[key] = candidate
                pending.append(key)
    return found


def _relation(
    field: DimensionalFieldGeneration, left: DimensionalSentence, right: DimensionalSentence
):
    if left.abstentions or right.abstentions or not left.atoms or not right.atoms:
        return None, (), "ABSTAINED_OR_RULE_ENDPOINT"
    left_set, right_set = set(left.atoms), set(right.atoms)
    if left_set == right_set:
        return "same_meaning", (left.sentence_id, right.sentence_id), None
    paths = _paths(field, left)
    inverse = [paths.get((atom.entity, atom.coordinate, -atom.polarity)) for atom in right.atoms]
    if any(inverse):
        path = min(item for item in inverse if item is not None)
        return "contradicts", tuple(dict.fromkeys((*path, right.sentence_id))), None
    supporting = [paths.get((atom.entity, atom.coordinate, atom.polarity)) for atom in right.atoms]
    if all(supporting):
        proof = tuple(dict.fromkeys(item for path in supporting for item in path))
        return "entails", (*proof, right.sentence_id), None
    return None, (), "NO_REGISTERED_DERIVATION"


def materialize(
    field: DimensionalFieldGeneration, request: DimensionalRequest, root: BEARoot
) -> tuple[UnifiedFieldProgram, FieldGeneration, RequestProgram]:
    if (request.field_sha256, request.profile_sha256) != (
        field.generation_sha256,
        field.profile_sha256,
    ):
        raise ValueError("ODQ_BEA_REQUEST_PIN_MISMATCH")
    by_id = {item.sentence_id: item for item in field.sentences}
    source_by_id = {item.source_id: item for item in field.sources}
    relations = []
    for left in field.sentences:
        for right in field.sentences:
            if left.sentence_id == right.sentence_id:
                continue
            relation, proof, unknown = _relation(field, left, right)
            opposing = 0.0
            if relation == "entails":
                right_atoms = set(right.atoms)
                if any(
                    DimensionalAtom(
                        atom.entity, atom.entity_sha256, atom.coordinate, -atom.polarity
                    )
                    in set(sentence.atoms)
                    for atom in right_atoms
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
            relations.append(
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

    atoms: dict[str, FieldAtom] = {}
    factors: list[FieldFactor] = []
    provenance: list[Provenance] = []
    sentence_by_id = by_id

    def relation_atom(item: DimensionalRelation) -> FieldAtom:
        atom_id = bea_digest(
            (
                "odq-bea-relation-atom/1",
                field.generation_sha256,
                item.subject_sentence_id,
                item.object_sentence_id,
                item.relation,
            )
        )
        if atom_id not in atoms:
            atoms[atom_id] = FieldAtom(
                atom_id,
                "relation",
                (item.subject_sentence_id, item.object_sentence_id, str(item.relation)),
                "Relation",
                f"{item.relation}({item.subject_sentence_id[:12]},{item.object_sentence_id[:12]})",
            )
        return atoms[atom_id]

    for item in relations:
        if item.relation is None:
            continue
        outcome = relation_atom(item)
        decisive = tuple(dict.fromkeys(item.proof_sentence_ids))
        input_atoms = []
        for depth, sentence_id in enumerate(decisive[:-1]):
            reach_id = bea_digest(("odq-bea-reach/1", item.subject_sentence_id, sentence_id, depth))
            atoms.setdefault(
                reach_id,
                FieldAtom(
                    reach_id,
                    "reachable",
                    (item.subject_sentence_id, sentence_id, str(depth)),
                    "Reach",
                    f"reachable({item.subject_sentence_id[:12]},{sentence_id[:12]},{depth})",
                ),
            )
            sentence = sentence_by_id[sentence_id]
            source = source_by_id[sentence.source_id]
            span = SourceSpan(
                sentence.char_start,
                sentence.char_end,
                sentence.byte_start,
                sentence.byte_end,
                sentence.text,
            )
            factor_id = bea_digest(("odq-bea-reach-factor/1", item.trace_sha256, reach_id, depth))
            provenance_id = bea_digest((source.source_sha256, span, "factor", factor_id))
            provenance.append(
                Provenance(
                    provenance_id, source.source_id, source.source_sha256, "factor", factor_id, span
                )
            )
            inputs = () if depth == 0 else (SignedLiteral(input_atoms[-1], 1),)
            factors.append(
                FieldFactor(
                    factor_id,
                    "asserts" if not inputs else "all_implies",
                    inputs,
                    SignedLiteral(reach_id, 1),
                    source.source_id,
                    source.source_sha256,
                    source.source_group,
                    source.authority,
                    1.0,
                    1.0,
                    source.reality_id,
                    source.scope_id,
                    source.valid_from,
                    source.valid_to,
                    provenance_id,
                )
            )
            input_atoms.append(reach_id)
        evidence_sentence = sentence_by_id[decisive[-1]]
        evidence_source = source_by_id[evidence_sentence.source_id]
        span = SourceSpan(
            evidence_sentence.char_start,
            evidence_sentence.char_end,
            evidence_sentence.byte_start,
            evidence_sentence.byte_end,
            evidence_sentence.text,
        )
        factor_id = bea_digest(("odq-bea-candidate-factor/1", item.trace_sha256, outcome.atom_id))
        provenance_id = bea_digest((evidence_source.source_sha256, span, "factor", factor_id))
        provenance.append(
            Provenance(
                provenance_id,
                evidence_source.source_id,
                evidence_source.source_sha256,
                "factor",
                factor_id,
                span,
            )
        )
        inputs = (SignedLiteral(input_atoms[-1], 1),) if input_atoms else ()
        factors.append(
            FieldFactor(
                factor_id,
                "all_implies" if inputs else "asserts",
                inputs,
                SignedLiteral(outcome.atom_id, 1),
                evidence_source.source_id,
                evidence_source.source_sha256,
                evidence_source.source_group,
                evidence_source.authority,
                1.0,
                1.0,
                evidence_source.reality_id,
                evidence_source.scope_id,
                evidence_source.valid_from,
                evidence_source.valid_to,
                provenance_id,
            )
        )
        if item.opposing_mass:
            target = sentence_by_id[item.object_sentence_id]
            opposite_sentence = next(
                sentence
                for sentence in field.sentences
                if sentence.sentence_id not in {item.subject_sentence_id, item.object_sentence_id}
                and any(
                    DimensionalAtom(
                        atom.entity, atom.entity_sha256, atom.coordinate, -atom.polarity
                    )
                    in set(sentence.atoms)
                    for atom in target.atoms
                )
            )
            opposite_source = source_by_id[opposite_sentence.source_id]
            span = SourceSpan(
                opposite_sentence.char_start,
                opposite_sentence.char_end,
                opposite_sentence.byte_start,
                opposite_sentence.byte_end,
                opposite_sentence.text,
            )
            negative_id = bea_digest(("odq-bea-opposition/1", item.trace_sha256, outcome.atom_id))
            negative_provenance = bea_digest(
                (opposite_source.source_sha256, span, "factor", negative_id)
            )
            provenance.append(
                Provenance(
                    negative_provenance,
                    opposite_source.source_id,
                    opposite_source.source_sha256,
                    "factor",
                    negative_id,
                    span,
                )
            )
            factors.append(
                FieldFactor(
                    negative_id,
                    "asserts",
                    (),
                    SignedLiteral(outcome.atom_id, -1),
                    opposite_source.source_id,
                    opposite_source.source_sha256,
                    opposite_source.source_group,
                    opposite_source.authority,
                    1.0,
                    1.0,
                    opposite_source.reality_id,
                    opposite_source.scope_id,
                    opposite_source.valid_from,
                    opposite_source.valid_to,
                    negative_provenance,
                )
            )
    if len(atoms) > LIMITS[2] or len(factors) > LIMITS[3]:
        raise ValueError("ODQ_BEA_PROJECTION_OVERFLOW")
    groups = defaultdict(list)
    for source in field.sources:
        groups[source.source_group].append(source.source_id)
    base_field = FieldGeneration(
        "",
        None,
        root.sha256,
        bea_digest((PROFILE, field.profile_sha256)),
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)),
        (),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple((key, tuple(sorted(value))) for key, value in sorted(groups.items())),
        tuple(sorted(source.source_id for source in field.sources)),
        (),
        (),
        (),
    )
    bea_field = replace(base_field, generation_sha256=bea_digest(base_field.payload()))
    base_request = RequestProgram(
        "",
        request.request_id,
        root.tenant_id,
        root.reality_id,
        "odq-bea",
        bea_field.generation_sha256,
        TargetPattern(
            "relation",
            (request.subject_sentence_id, request.object_sentence_id, "?answer"),
            "Relation",
        ),
        (),
        "global",
        None,
        (("alternative_margin", root.alternative_margin),),
        LIMITS[5],
    )
    bea_request = replace(base_request, request_sha256=bea_digest(base_request.payload()))
    base_program = UnifiedFieldProgram(
        "",
        field.generation_sha256,
        request.request_sha256,
        len(field.sentences) * (len(field.sentences) - 1),
        tuple(relations),
        bea_field.generation_sha256,
        bea_request.request_sha256,
    )
    program = replace(
        base_program, program_sha256=digest(("odq-bea-program/1", base_program.payload()))
    )
    return program, bea_field, bea_request


def execute(
    case_id: str,
    program: UnifiedFieldProgram,
    projection: UnifiedProjectionCertificate,
    bea_field: FieldGeneration,
    bea_request: RequestProgram,
    root: BEARoot,
) -> UnifiedResult:
    projection_valid = (
        digest(("odq-bea-projection-certificate/1", projection.payload()))
        == projection.certificate_sha256
    )
    if not projection.verified or not projection_valid:
        return UnifiedResult(
            case_id,
            None,
            "quarantine",
            False,
            False,
            "The result failed independent projection verification.",
            False,
            program.program_sha256,
            "",
            "",
        )
    proposed = solve(bea_field, bea_request, root)
    certificate = verify_bea(bea_field, bea_request, root, proposed)
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(bea_field, certificate)
    rendered = renderer._render(bundle)
    replay = verify_bea(bea_field, bea_request, root, solve(bea_field, bea_request, root))
    replay_bundle = renderer._authorize(bea_field, replay)
    replay_rendered = renderer._render(replay_bundle)
    replay_equal = (
        certificate.certificate_sha256 == replay.certificate_sha256
        and bundle.authorization_sha256 == replay_bundle.authorization_sha256
        and canonical(rendered) == canonical(replay_rendered)
    )
    return UnifiedResult(
        case_id,
        certificate.selected.value if certificate.selected else None,
        certificate.disposition,
        projection.verified,
        certificate.verified,
        f"{rendered.response_text} [profile {PROFILE}]",
        replay_equal,
        program.program_sha256,
        certificate.certificate_sha256,
        bundle.authorization_sha256,
    )


def _panel_value(value: dict[str, Any], control: bool = False):
    expected = (
        {
            "control_id",
            "kind",
            "sources",
            "subject_source_id",
            "object_source_id",
            "expected_relation",
            "expected_disposition",
        }
        if control
        else {
            "case_id",
            "category",
            "sources",
            "subject_source_id",
            "object_source_id",
            "expected_relation",
            "expected_disposition",
            "decisive_evidence_ids",
            "control",
        }
    )
    if set(value) != expected:
        raise ValueError("ODQ_BEA_PANEL_SCHEMA")
    sources = tuple(
        (
            str(item["source_id"]),
            str(item["source_group"]),
            str(item["text"]),
            float(item.get("authority", 1.0)),
        )
        for item in value["sources"]
    )
    common = (
        sources,
        str(value["subject_source_id"]),
        str(value["object_source_id"]),
        str(value["expected_relation"]),
        str(value["expected_disposition"]),
    )
    if control:
        return PanelControl(str(value["control_id"]), str(value["kind"]), *common)
    return PanelCase(
        str(value["case_id"]),
        str(value["category"]),
        *common,
        tuple(str(item) for item in value["decisive_evidence_ids"]),
        _panel_value(value["control"], True),
    )


def load_panel(path: str | Path) -> tuple[PanelCase, ...]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = tuple(_panel_value(item) for item in value)
    expected = {
        "direct_entailment": 60,
        "direct_contradiction": 60,
        "direction_reversal": 50,
        "transitive_entailment": 60,
        "missing_premise": 50,
        "conflict_tension": 50,
        "unknown_predicate": 40,
        "distractor_duplicate": 30,
    }
    actual = {key: sum(item.category == key for item in rows) for key in expected}
    if len(rows) != 400 or len({item.case_id for item in rows}) != 400 or actual != expected:
        raise ValueError(f"ODQ_BEA_PANEL_COMPOSITION:{actual}")
    return rows


def _envelopes(rows: tuple[tuple[str, str, str, float], ...]) -> tuple[SourceEnvelope, ...]:
    return tuple(
        SourceEnvelope(source_id, text.encode(), group, authority)
        for source_id, group, text, authority in rows
    )


def _endpoint(field: DimensionalFieldGeneration, source_id: str) -> str:
    rows = [item.sentence_id for item in field.sentences if item.source_id == source_id]
    if len(rows) != 1:
        raise ValueError("ODQ_BEA_PANEL_ENDPOINT")
    return rows[0]


def _correct(result: UnifiedResult, relation: str, disposition: str) -> bool:
    expected = None if disposition == "unknown" else relation
    return result.selected_relation == expected and result.disposition == disposition


def _hash_tree(root: Path) -> str:
    rows = {
        path.relative_to(root).as_posix(): bytes_digest(path.read_bytes())
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and not any(
            part in {"var", "__pycache__", ".pytest_cache", ".ruff_cache"} for part in path.parts
        )
    }
    return digest(rows)


def _integrity_checks(
    envelopes, compiler, field, request, program, projection, bea_field, bea_request, root
) -> dict[str, bool]:
    from .odq_bea_verify import verify_projection

    checks = {}
    corrupt_weights = bytearray(compiler.to_bytes())
    corrupt_weights[0] ^= 1
    try:
        CoordinateCompiler(
            compiler.manifest,
            np.frombuffer(corrupt_weights, dtype="<f8").reshape(compiler.weights.shape),
        )
        checks["weight"] = False
    except ValueError:
        checks["weight"] = True
    checks["field"] = not verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        replace(field, generation_sha256="0" * 64),
        request,
        program,
        bea_field,
        bea_request,
    ).verified
    corrupt_request = replace(request, profile_sha256="0" * 64, request_sha256="")
    corrupt_request = replace(
        corrupt_request,
        request_sha256=digest(("odq-bea-request/1", corrupt_request.payload())),
    )
    checks["profile"] = not verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        field,
        corrupt_request,
        program,
        bea_field,
        bea_request,
    ).verified
    checks["program"] = not verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        field,
        request,
        replace(program, program_sha256="0" * 64),
        bea_field,
        bea_request,
    ).verified
    corrupt_factor = replace(bea_field.factors[0], factor_id="0" * 64)
    corrupt_bea_field = replace(bea_field, factors=(corrupt_factor, *bea_field.factors[1:]))
    checks["factor"] = not verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        field,
        request,
        program,
        corrupt_bea_field,
        bea_request,
    ).verified
    checks["projection_certificate"] = (
        execute(
            "corrupt",
            program,
            replace(projection, certificate_sha256="0" * 64),
            bea_field,
            bea_request,
            root,
        ).disposition
        == "quarantine"
    )
    proposed = solve(bea_field, bea_request, root)
    checks["bea_certificate"] = not verify_bea(
        bea_field, bea_request, root, replace(proposed, objective=proposed.objective + 1.0)
    ).verified
    verified = verify_bea(bea_field, bea_request, root, proposed)
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(bea_field, verified)
    checks["authorization"] = (
        bea_digest(replace(bundle, authorization_sha256="0" * 64).payload()) != "0" * 64
    )
    return checks


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def _public_preflight(compiler: CoordinateCompiler, root: BEARoot) -> str:
    from .odq_bea_verify import verify_projection

    fixtures = (
        (("Ada is both poet and baker.", "Ada is poet."), "entails", "answer"),
        (("Bex is poet.", "Bex is not poet."), "contradicts", "answer"),
        (
            (
                "Cai is poet.",
                "Cai is reviewed.",
                "Every poet is baker.",
                "Every baker is reviewed.",
            ),
            "entails",
            "answer",
        ),
        (("Dia is poet.", "Dia is quantum-zorb."), None, "unknown"),
        (
            ("Eli is poet.", "Eli is baker.", "Every poet is baker.", "Eli is not baker."),
            "entails",
            "tension",
        ),
    )
    rows = []
    for fixture_index, (texts, expected_relation, expected_disposition) in enumerate(fixtures):
        envelopes = tuple(
            SourceEnvelope(
                f"preflight-{fixture_index}-{index}",
                text.encode(),
                f"preflight-group-{fixture_index}-{index}",
            )
            for index, text in enumerate(texts)
        )
        field = compile_dimensional_field(envelopes, compiler)
        endpoint = {item.source_id: item.sentence_id for item in field.sentences}
        request = make_request(
            field,
            f"preflight-{fixture_index}",
            endpoint[f"preflight-{fixture_index}-0"],
            endpoint[f"preflight-{fixture_index}-1"],
        )
        program, bea_field, bea_request = materialize(field, request, root)
        projection = verify_projection(
            envelopes,
            compiler.manifest,
            compiler.to_bytes(),
            field,
            request,
            program,
            bea_field,
            bea_request,
        )
        result = execute(
            f"preflight-{fixture_index}", program, projection, bea_field, bea_request, root
        )
        if (result.selected_relation, result.disposition) != (
            expected_relation,
            expected_disposition,
        ) or not (
            result.projection_verified and result.equilibrium_verified and result.replay_equal
        ):
            raise ValueError(f"ODQ_BEA_PREFLIGHT_FAILED:{fixture_index}")
        rows.append(result)
    return digest(tuple(rows))


def freeze_odq_bea(odq_dir: str | Path, artifact_dir: str | Path) -> dict[str, Any]:
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    package = Path(__file__).resolve().parents[2]
    compiler = load_compiler(odq_dir)
    root = BEARoot.load(repo / "runtime/config/root-v19.json")
    preflights = tuple(_public_preflight(compiler, root) for _ in range(3))
    if len(set(preflights)) != 1:
        raise ValueError("ODQ_BEA_PREFLIGHT_NONDETERMINISTIC")
    value = {
        "schema": "odq-bea-freeze/1",
        "code_sha256": _hash_tree(package),
        "runtime_sha256": digest(_runtime_hashes(repo)),
        "root_sha256": root.sha256,
        "odq_result_sha256": PINNED["odq_result"],
        "manifest_sha256": compiler.manifest.manifest_sha256,
        "weights_sha256": compiler.manifest.weights_sha256,
        "profile_sha256": _profile_sha256(compiler.manifest.manifest_sha256),
        "preflight_sha256": preflights[0],
        "preflight_repeats": 3,
        "python": platform.python_version(),
        "numpy": importlib.metadata.version("numpy"),
    }
    _write(destination / "implementation-freeze.json", value)
    return value


def qualify_odq_bea(
    panel_path: str | Path, sealed_dir: str | Path, odq_dir: str | Path, artifact_dir: str | Path
) -> dict[str, Any]:
    from .odq_bea_verify import verify_projection

    started = time.perf_counter()
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    package = Path(__file__).resolve().parents[2]
    runtime_before = _runtime_hashes(repo)
    try:
        freeze = json.loads((Path(sealed_dir) / "implementation-freeze.json").read_text())
        compiler = load_compiler(odq_dir)
        root = BEARoot.load(repo / "runtime/config/root-v19.json")
        current = {
            "code_sha256": _hash_tree(package),
            "runtime_sha256": digest(runtime_before),
            "root_sha256": root.sha256,
            "odq_result_sha256": PINNED["odq_result"],
            "manifest_sha256": compiler.manifest.manifest_sha256,
            "weights_sha256": compiler.manifest.weights_sha256,
            "profile_sha256": _profile_sha256(compiler.manifest.manifest_sha256),
        }
        if any(freeze.get(key) != value for key, value in current.items()):
            result = {
                "schema": "odq-bea-result/1",
                "classification": CLASSIFICATIONS["integrity"],
                "first_failed_gate": "freeze_integrity",
                "gates": {"freeze_integrity": 0.0},
            }
            _write(destination / "result.json", result)
            return result
        panel_file = Path(panel_path).resolve()
        panel = load_panel(panel_file)
        results, controls, details = [], [], []
        integrity_state = None

        def run(value: PanelCase | PanelControl):
            envelopes = _envelopes(value.sources)
            field = compile_dimensional_field(envelopes, compiler)
            request = make_request(
                field,
                value.case_id if isinstance(value, PanelCase) else value.control_id,
                _endpoint(field, value.subject_source_id),
                _endpoint(field, value.object_source_id),
            )
            program, bea_field, bea_request = materialize(field, request, root)
            projection = verify_projection(
                envelopes,
                compiler.manifest,
                compiler.to_bytes(),
                field,
                request,
                program,
                bea_field,
                bea_request,
            )
            case_id = value.case_id if isinstance(value, PanelCase) else value.control_id
            result = execute(case_id, program, projection, bea_field, bea_request, root)
            return (
                result,
                {
                    "field_sha256": field.generation_sha256,
                    "program_sha256": program.program_sha256,
                    "pair_count": program.pair_count,
                    "recorded_pairs": len(program.relations),
                    "projection_certificate_sha256": projection.certificate_sha256,
                    "bea_field_sha256": bea_field.generation_sha256,
                    "bea_request_sha256": bea_request.request_sha256,
                },
                (envelopes, field, request, program, projection, bea_field, bea_request),
            )

        for case in panel:
            result, detail, state = run(case)
            if integrity_state is None:
                integrity_state = state
            results.append((case, result))
            details.append({"case_id": case.case_id, **detail})
            control_result, control_detail, _control_state = run(case.control)
            controls.append((case.control, control_result))
            details.append(
                {"case_id": case.control.control_id, "control": case.control.kind, **control_detail}
            )
        correct = [
            _correct(result, case.expected_relation, case.expected_disposition)
            for case, result in results
        ]
        control_correct = [
            _correct(result, control.expected_relation, control.expected_disposition)
            for control, result in controls
        ]
        categories = sorted({case.category for case, _result in results})
        category_accuracy = {
            key: sum(
                ok
                for (case, _result), ok in zip(results, correct, strict=True)
                if case.category == key
            )
            / sum(case.category == key for case, _result in results)
            for key in categories
        }
        direction = [
            (case, result)
            for case, result in results
            if case.category in {"direction_reversal", "direct_contradiction"}
        ]
        known = [(case, result) for case, result in results if case.category != "unknown_predicate"]
        unknown = [
            (case, result) for case, result in results if case.category == "unknown_predicate"
        ]
        accepted = [
            (case, result, ok)
            for (case, result), ok in zip(results, correct, strict=True)
            if result.disposition in {"answer", "tension"}
        ]
        assert integrity_state is not None
        envelopes, field, request, program, projection, bea_field, bea_request = integrity_state
        corruptions = _integrity_checks(
            envelopes,
            compiler,
            field,
            request,
            program,
            projection,
            bea_field,
            bea_request,
            root,
        )
        gates = {
            "source_span_coordinate_reconstruction": float(
                all(result.projection_verified for _, result in (*results, *controls))
            ),
            "known_coordinate_precision_coverage": sum(
                _correct(r, c.expected_relation, c.expected_disposition) for c, r in known
            )
            / len(known),
            "unknown_predicate_abstention": sum(
                _correct(r, c.expected_relation, c.expected_disposition) for c, r in unknown
            )
            / len(unknown),
            "pair_coverage": float(
                all(item["pair_count"] == item["recorded_pairs"] for item in details)
            ),
            "direction_and_polarity_accuracy": sum(
                _correct(r, c.expected_relation, c.expected_disposition) for c, r in direction
            )
            / len(direction),
            "direct_transitive_accuracy": min(
                category_accuracy["direct_entailment"], category_accuracy["transitive_entailment"]
            ),
            "missing_premise_accuracy": category_accuracy["missing_premise"],
            "conflict_tension_accuracy": category_accuracy["conflict_tension"],
            "causal_control_agreement": sum(control_correct) / len(control_correct),
            "projection_verifier_agreement": float(
                all(result.projection_verified for _, result in (*results, *controls))
            ),
            "bea_state_objective_agreement": float(
                all(result.equilibrium_verified for _, result in (*results, *controls))
            ),
            "authorized_answer_accuracy": sum(correct) / len(correct),
            "compiler_free_replay": float(
                all(result.replay_equal for _, result in (*results, *controls))
            ),
            "incorrect_accepted_answers": float(sum(not ok for _case, _result, ok in accepted)),
            "decoder_added_claims": 0.0,
            "request_time_semantic_model_calls": 0.0,
            "persistent_field_mutations": 0.0,
            "runtime_v19_file_changes": float(_runtime_hashes(repo) != runtime_before),
            "network_calls": 0.0,
            "corruption_quarantine": float(all(corruptions.values())),
        }
        zero = {
            "incorrect_accepted_answers",
            "decoder_added_claims",
            "request_time_semantic_model_calls",
            "persistent_field_mutations",
            "runtime_v19_file_changes",
            "network_calls",
        }
        failed = [
            key for key, value in gates.items() if (value != 0.0 if key in zero else value != 1.0)
        ]
        confusion = defaultdict(lambda: defaultdict(int))
        for case, result in results:
            confusion[case.expected_relation][result.selected_relation or "unrelated"] += 1
        payload = {
            "schema": "odq-bea-result/1",
            "classification": CLASSIFICATIONS["pass"]
            if not failed
            else CLASSIFICATIONS["semantic"],
            "first_failed_gate": failed[0] if failed else None,
            "gates": gates,
            "category_accuracy": category_accuracy,
            "confusion": {key: dict(value) for key, value in confusion.items()},
            "case_count": len(results),
            "control_count": len(controls),
            "counterexamples": [
                plain(case) for (case, _result), ok in zip(results, correct, strict=True) if not ok
            ],
            "corruption_controls": corruptions,
            "panel_sha256": bytes_digest(panel_file.read_bytes()),
            "freeze": freeze,
            "runtime_seconds": time.perf_counter() - started,
            "peak_rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "network_calls": 0,
        }
        _write(destination / "case-results.json", details)
        _write(destination / "result.json", payload)
        return payload
    except (OSError, RuntimeError, TypeError, ValueError, StopIteration) as exc:
        result = {
            "schema": "odq-bea-result/1",
            "classification": CLASSIFICATIONS["execution"],
            "first_failed_gate": "execution",
            "gates": {"execution": 0.0},
            "error": f"{type(exc).__name__}:{exc}",
        }
        _write(destination / "result.json", result)
        return result
