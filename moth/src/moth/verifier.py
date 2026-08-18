"""Independent Moth projection checks; v19 remains equilibrium authority."""

from __future__ import annotations

from typing import Any

from parasite_v1.contracts import digest as parasite_digest

from .contracts import GroundedProgram
from .dimensions import construction_regex
from .grounding import atom_key


def verify_projection(
    program: GroundedProgram,
    artifacts: list[dict[str, Any]],
    dimensions: list[dict[str, Any]],
    field: Any,
    request: Any,
) -> tuple[bool, tuple[str, ...]]:
    failures: list[str] = []
    sentence_map = {
        (artifact["source"]["source_id"], sentence["sentence_id"]): sentence
        for artifact in artifacts
        for sentence in artifact["sentences"]
    }
    contracts = [item for dimension in dimensions for item in dimension["predicates"]]
    for hypothesis in program.predicates:
        sentence = sentence_map.get((hypothesis.source_id, hypothesis.sentence_id))
        if not sentence:
            failures.append("HYPOTHESIS_SOURCE_MISSING")
            continue
        valid = False
        for contract in contracts:
            if contract["predicate"] != hypothesis.predicate:
                continue
            if any(
                construction_regex(template, contract["slots"]).fullmatch(sentence["text"])
                for template in contract["constructions"]
            ):
                valid = True
                break
        if not valid:
            failures.append("HYPOTHESIS_CONSTRUCTION_MISMATCH")
    if any(item.accepted or item.rejection_reason is None for item in program.rejected):
        failures.append("REJECTED_HYPOTHESIS_INVALID")
    fact_keys = {(item.predicate, item.arguments) for item in program.predicates}
    expected_conflicts = set()
    for dimension in dimensions:
        for left, right in dimension.get("incompatibilities", []):
            for predicate, arguments in fact_keys:
                if predicate == left and (right, arguments) in fact_keys:
                    expected_conflicts.add(atom_key("unresolved_conflict", arguments))
    if expected_conflicts != set(program.conflicts):
        failures.append("GENERIC_CONFLICT_CLOSURE_MISMATCH")
    if field.generation_sha256 != parasite_digest(field.payload()):
        failures.append("BEA_FIELD_HASH_MISMATCH")
    if request.request_sha256 != parasite_digest(request.payload()):
        failures.append("BEA_REQUEST_HASH_MISMATCH")
    if request.pinned_generation_sha256 != field.generation_sha256:
        failures.append("PINNED_FIELD_MISMATCH")
    target_atoms = [item for item in field.atoms if item.predicate == "decision"]
    if {item.arguments[-1] for item in target_atoms} != {
        "approve", "request_changes", "reject", "unknown"
    }:
        failures.append("CATEGORICAL_CANDIDATE_COVERAGE_MISMATCH")
    for factor in field.factors:
        if factor.outcome.polarity < 0:
            atom = next(item for item in field.atoms if item.atom_id == factor.outcome.atom_id)
            if atom.predicate == "decision":
                failures.append("NEGATIVE_TARGET_DECISION_FORBIDDEN")
    if len(field.atoms) > 512 or len(field.factors) > 1024:
        failures.append("MOTH_PROGRAM_RESOURCE_LIMIT")
    return not failures, tuple(sorted(set(failures)))
