"""Exhaustive projection, v19 lowering, authorization, and replay for SBQ-1."""

from __future__ import annotations

from dataclasses import replace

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

from .contracts import (
    EphemeralFieldProgram,
    PairExclusion,
    ProjectedRelation,
    ProjectionCertificate,
    SBQFieldArtifacts,
    SBQResult,
    SemanticRequest,
    digest,
)
from .head import (
    RELATIONS,
    FrozenHead,
    exact_relation,
    feature_vector,
    field_sentence_artifacts,
)


def make_request(
    artifacts: SBQFieldArtifacts,
    head: FrozenHead,
    subject_sentence_id: str,
    object_sentence_id: str,
    question: str,
    request_id: str,
) -> SemanticRequest:
    base = SemanticRequest(
        "", request_id, artifacts.field.generation_sha256, head.manifest.manifest_sha256,
        subject_sentence_id, object_sentence_id, question,
    )
    return replace(base, request_sha256=digest(("sbq-request/1", base.payload())))


def _applicable(left, right, request: SemanticRequest) -> str | None:
    if left.reality_id != request.reality_id or right.reality_id != request.reality_id:
        return "REALITY_MISMATCH"
    if left.scope_id not in {"global", request.scope_id} or right.scope_id not in {"global", request.scope_id}:
        return "SCOPE_MISMATCH"
    if request.valid_at is not None:
        for item in (left, right):
            if ((item.valid_from is not None and item.valid_from > request.valid_at)
                    or (item.valid_to is not None and item.valid_to < request.valid_at)):
                return "TIME_MISMATCH"
    return None


def project(
    artifacts: SBQFieldArtifacts,
    request: SemanticRequest,
    head: FrozenHead,
    question_vector: np.ndarray,
    bea_root: BEARoot,
) -> tuple[EphemeralFieldProgram, FieldGeneration, RequestProgram]:
    if request.field_sha256 != artifacts.field.generation_sha256:
        raise ValueError("SBQ_REQUEST_FIELD_MISMATCH")
    if request.profile_sha256 != head.manifest.manifest_sha256:
        raise ValueError("SBQ_REQUEST_PROFILE_MISMATCH")
    field = artifacts.field
    by_id = {item.sentence_id: item for item in field.sentences}
    if request.subject_sentence_id not in by_id or request.object_sentence_id not in by_id:
        raise ValueError("SBQ_REQUEST_ENDPOINT_MISSING")
    arrays = field_sentence_artifacts(artifacts)
    projected, exclusions = [], []
    for left in field.sentences:
        for right in field.sentences:
            if left.sentence_id == right.sentence_id:
                continue
            reason = _applicable(left, right, request)
            if reason:
                exclusions.append(PairExclusion(left.sentence_id, right.sentence_id, reason))
                continue
            feature = feature_vector(arrays[left.sentence_id], arrays[right.sentence_id], question_vector)
            probability = head.probabilities(feature.reshape(1, -1))[0]
            exact = exact_relation(left.text, right.text)
            if exact is not None:
                probability = np.zeros(4, dtype=np.float64)
                probability[RELATIONS.index(exact)] = 1.0
            selected_index = int(np.argmax(probability))
            selected, positive = RELATIONS[selected_index], float(probability[selected_index])
            opposing = float(max(value for index, value in enumerate(probability) if index != selected_index))
            accepted = exact is not None or positive >= head.manifest.threshold
            trace = digest((
                "sbq-projection-trace/1", left.sentence_id, right.sentence_id,
                tuple(float(item) for item in probability), exact, accepted,
            ))
            projected.append(ProjectedRelation(
                left.sentence_id, right.sentence_id, selected,
                tuple(zip(RELATIONS, (float(item) for item in probability), strict=True)),
                positive, opposing, max(0.0, 1.0 - positive - opposing), accepted, exact, trace,
            ))

    atoms: dict[tuple[str, str, str], FieldAtom] = {}
    factors: list[FieldFactor] = []
    provenance: list[Provenance] = []
    source_by_id = {item.source_id: item for item in field.sources}
    sentence_by_id = {item.sentence_id: item for item in field.sentences}

    def atom(left_id: str, right_id: str, relation: str) -> FieldAtom:
        key = (left_id, right_id, relation)
        if key not in atoms:
            atom_id = bea_digest(("sbq-relation-atom/1", *key))
            atoms[key] = FieldAtom(
                atom_id, "relation", key, "Relation",
                f"{relation}({left_id[:12]},{right_id[:12]})",
            )
        return atoms[key]

    for relation in RELATIONS:
        atom(request.subject_sentence_id, request.object_sentence_id, relation)
    for item in projected:
        if not item.accepted or item.relation == "unrelated":
            continue
        outcome = atom(item.subject_sentence_id, item.object_sentence_id, item.relation)
        sentence = sentence_by_id[item.subject_sentence_id]
        source = source_by_id[sentence.source_id]
        span = SourceSpan(
            sentence.char_start, sentence.char_end, sentence.byte_start, sentence.byte_end,
            sentence.text,
        )
        factor_id = bea_digest(("sbq-asserts/1", item.trace_sha256, outcome.atom_id))
        provenance_id = bea_digest((source.source_sha256, span, "factor", factor_id))
        provenance.append(Provenance(
            provenance_id, source.source_id, source.source_sha256, "factor", factor_id, span
        ))
        factors.append(FieldFactor(
            factor_id, "asserts", (), SignedLiteral(outcome.atom_id, 1), source.source_id,
            source.source_sha256, source.source_group, source.authority, item.positive_mass, 1.0,
            sentence.reality_id, sentence.scope_id, sentence.valid_from, sentence.valid_to,
            provenance_id,
        ))
        if item.opposing_mass >= head.manifest.threshold:
            negative_id = bea_digest(("sbq-opposes/1", item.trace_sha256, outcome.atom_id))
            negative_provenance = bea_digest((source.source_sha256, span, "factor", negative_id))
            provenance.append(Provenance(
                negative_provenance, source.source_id, source.source_sha256,
                "factor", negative_id, span,
            ))
            factors.append(FieldFactor(
                negative_id, "asserts", (), SignedLiteral(outcome.atom_id, -1), source.source_id,
                source.source_sha256, source.source_group, source.authority,
                item.opposing_mass, 1.0, sentence.reality_id, sentence.scope_id,
                sentence.valid_from, sentence.valid_to, negative_provenance,
            ))

    accepted = {(item.subject_sentence_id, item.object_sentence_id, item.relation): item for item in projected if item.accepted}
    sentence_ids = tuple(item.sentence_id for item in field.sentences)
    for left in sentence_ids:
        for middle in sentence_ids:
            for right in sentence_ids:
                if len({left, middle, right}) < 3:
                    continue
                for first_relation in ("same_meaning", "entails"):
                    if ((left, middle, first_relation) not in accepted
                            or (middle, right, "entails") not in accepted):
                        continue
                    first, second, outcome = (
                        atom(left, middle, first_relation), atom(middle, right, "entails"),
                        atom(left, right, "entails"),
                    )
                    factor_id = bea_digest(("sbq-compose/1", first.atom_id, second.atom_id, outcome.atom_id))
                    source = source_by_id[sentence_by_id[middle].source_id]
                    sentence = sentence_by_id[middle]
                    span = SourceSpan(sentence.char_start, sentence.char_end, sentence.byte_start, sentence.byte_end, sentence.text)
                    provenance_id = bea_digest((source.source_sha256, span, "factor", factor_id))
                    provenance.append(Provenance(provenance_id, source.source_id, source.source_sha256, "factor", factor_id, span))
                    factors.append(FieldFactor(
                        factor_id, "all_implies", (SignedLiteral(first.atom_id, 1), SignedLiteral(second.atom_id, 1)),
                        SignedLiteral(outcome.atom_id, 1), source.source_id, source.source_sha256,
                        source.source_group, source.authority, 1.0, 1.0, sentence.reality_id,
                        sentence.scope_id, sentence.valid_from, sentence.valid_to, provenance_id,
                    ))
    if len(atoms) > 512 or len(factors) > 1024:
        raise ValueError("SBQ_PROJECTION_OVERFLOW")
    base_field = FieldGeneration(
        "", None, bea_root.sha256, bea_digest(("sbq-lowering/1", request.profile_sha256)),
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)), (),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple(sorted((item.source_group, (item.source_id,)) for item in field.sources)),
        tuple(sorted(item.source_id for item in field.sources)), (), (), (),
    )
    bea_field = replace(base_field, generation_sha256=bea_digest(base_field.payload()))
    base_request = RequestProgram(
        "", request.request_id, bea_root.tenant_id, bea_root.reality_id, "sbq",
        bea_field.generation_sha256,
        TargetPattern("relation", (request.subject_sentence_id, request.object_sentence_id, "?answer"), "Relation"),
        (), request.scope_id, request.valid_at, (("alternative_margin", bea_root.alternative_margin),),
        min(64, bea_root.maximum_sweeps),
    )
    bea_request = replace(base_request, request_sha256=bea_digest(base_request.payload()))
    base_program = EphemeralFieldProgram(
        "", field.generation_sha256, request.request_sha256, request.profile_sha256,
        len(field.sentences) * (len(field.sentences) - 1), tuple(projected), tuple(exclusions),
        bea_field.generation_sha256, bea_request.request_sha256,
    )
    program = replace(base_program, program_sha256=digest(("sbq-program/1", base_program.payload())))
    return program, bea_field, bea_request


def run_program(
    case_id: str,
    expected_relation: str,
    program: EphemeralFieldProgram,
    projection_certificate: ProjectionCertificate,
    field: FieldGeneration,
    request: RequestProgram,
    root: BEARoot,
) -> SBQResult:
    if not projection_certificate.verified:
        return SBQResult(
            case_id, expected_relation, None, "quarantine", False, False,
            "The result failed independent projection verification and was quarantined.",
            False, program.program_sha256, "",
        )
    proposed = solve(field, request, root)
    certificate = verify_bea(field, request, root, proposed)
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(field, certificate)
    rendered = renderer._render(bundle)
    response = f"{rendered.response_text} [profile semantic-consistency-v1]"
    selected = certificate.selected.value if certificate.selected is not None else None
    replay_proposed = solve(field, request, root)
    replay_certificate = verify_bea(field, request, root, replay_proposed)
    replay_bundle = renderer._authorize(field, replay_certificate)
    replay_rendered = renderer._render(replay_bundle)
    replay_response = f"{replay_rendered.response_text} [profile semantic-consistency-v1]"
    replay_equal = (
        certificate.certificate_sha256 == replay_certificate.certificate_sha256
        and bundle.authorization_sha256 == replay_bundle.authorization_sha256
        and response == replay_response
    )
    return SBQResult(
        case_id, expected_relation, selected, certificate.disposition,
        projection_certificate.verified, certificate.verified, response, replay_equal,
        program.program_sha256, bundle.authorization_sha256,
    )
