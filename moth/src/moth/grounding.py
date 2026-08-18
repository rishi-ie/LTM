"""Runtime object, predicate, contradiction and obligation grounding."""

from __future__ import annotations

import unicodedata
from dataclasses import replace
from typing import Any

from .contracts import GroundedProgram, GroundedRule, PredicateHypothesis
from .dimensions import construction_regex
from .hashing import digest


def canonical_surface(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def identity_serial(value: str) -> str:
    return digest(canonical_surface(value).encode("utf-8"), "moth/identity-serial/1")


def atom_key(predicate: str, arguments: tuple[str, ...]) -> str:
    return f"{predicate}({','.join(arguments)})"


def _match_predicates(
    artifacts: list[dict[str, Any]], dimensions: list[dict[str, Any]]
) -> tuple[list[PredicateHypothesis], dict[str, str], list[PredicateHypothesis]]:
    accepted: dict[tuple[str, tuple[str, ...], str, str], PredicateHypothesis] = {}
    surfaces: dict[str, str] = {}
    rejected: list[PredicateHypothesis] = []
    for artifact in artifacts:
        source = artifact["source"]
        for sentence in artifact["sentences"]:
            if not sentence["executable"]:
                continue
            for dimension in dimensions:
                for contract in dimension["predicates"]:
                    slots = contract["slots"]
                    for construction in contract["constructions"]:
                        found = construction_regex(construction, slots).fullmatch(sentence["text"])
                        if not found:
                            continue
                        serials = []
                        for parameter in contract["parameters"]:
                            slot = contract["argument_slots"][parameter]
                            surface = found[slot]
                            serial = identity_serial(surface)
                            surfaces.setdefault(serial, surface)
                            serials.append(serial)
                        arguments = tuple(serials)
                        hypothesis_id = digest(
                            (
                                contract["predicate"],
                                arguments,
                                source["source_id"],
                                sentence["sentence_id"],
                            ),
                            "moth/predicate-hypothesis/1",
                        )
                        hypothesis = PredicateHypothesis(
                            hypothesis_id,
                            contract["predicate"],
                            arguments,
                            1,
                            source["source_id"],
                            sentence["sentence_id"],
                            sentence["char_start"],
                            sentence["char_end"],
                            1.0,
                            source["independent_source_key"],
                            float(source["authority"]),
                        )
                        accepted[
                            (contract["predicate"], arguments, source["source_id"], sentence["sentence_id"])
                        ] = hypothesis
    return list(accepted.values()), surfaces, rejected


def ground_program(
    *,
    request_id: str,
    target_surface: str,
    artifacts: list[dict[str, Any]],
    dimensions: list[dict[str, Any]],
) -> GroundedProgram:
    predicates, surfaces, rejected = _match_predicates(artifacts, dimensions)
    target_serial = identity_serial(target_surface)
    surfaces.setdefault(target_serial, target_surface)
    matched_sentences = {(item.source_id, item.sentence_id) for item in predicates}
    unsupported_target = []
    for artifact in artifacts:
        source = artifact["source"]
        for sentence in artifact["sentences"]:
            if (
                sentence["executable"]
                and canonical_surface(target_surface) in canonical_surface(sentence["text"])
                and (source["source_id"], sentence["sentence_id"]) not in matched_sentences
            ):
                hypothesis_id = digest(
                    (source["source_id"], sentence["sentence_id"], "unregistered_construction"),
                    "moth/rejected-hypothesis/1",
                )
                row = PredicateHypothesis(
                    hypothesis_id,
                    "unknown",
                    (target_serial,),
                    1,
                    source["source_id"],
                    sentence["sentence_id"],
                    sentence["char_start"],
                    sentence["char_end"],
                    0.0,
                    source["independent_source_key"],
                    float(source["authority"]),
                    False,
                    "unregistered_construction",
                )
                rejected.append(row)
                unsupported_target.append(row)
    facts = {(item.predicate, item.arguments): item for item in predicates}
    derived: set[str] = set()
    conflicts: list[str] = []
    rules: list[GroundedRule] = []
    supports: dict[str, tuple[float, tuple[str, ...]]] = {}
    if unsupported_target:
        supports["unknown"] = (
            max(float(item["decision_weights"]["unknown"]) for item in dimensions),
            (),
        )

    def connected(arguments: tuple[str, ...]) -> bool:
        if target_serial in arguments:
            return True
        return any(
            target_serial in declaration.arguments and set(arguments) & set(declaration.arguments)
            for declaration in predicates
        )

    for dimension in dimensions:
        for left, right in dimension.get("incompatibilities", []):
            left_rows = [item for item in predicates if item.predicate == left]
            right_map = {item.arguments: item for item in predicates if item.predicate == right}
            for left_row in left_rows:
                right_row = right_map.get(left_row.arguments)
                if not right_row or not connected(left_row.arguments):
                    continue
                conflict = atom_key("unresolved_conflict", left_row.arguments)
                lock = atom_key("conflict_lock", (target_serial,))
                derived.update((conflict, lock))
                conflicts.append(conflict)
                rules.extend(
                    (
                        GroundedRule(
                            digest((left_row.hypothesis_id, right_row.hypothesis_id, conflict), "moth/rule/1"),
                            (left_row.hypothesis_id, right_row.hypothesis_id),
                            conflict,
                            1.0,
                            "generic_incompatibility",
                        ),
                        GroundedRule(
                            digest((conflict, lock), "moth/rule/1"),
                            (conflict,),
                            lock,
                            1.0,
                            "conflict_lock",
                        ),
                    )
                )
                supports["unknown"] = (
                    float(dimension["decision_weights"]["unknown"]),
                    (left_row.hypothesis_id, right_row.hypothesis_id),
                )

    relevant = [item for item in predicates if target_serial in item.arguments]
    by_name: dict[str, list[PredicateHypothesis]] = {}
    for item in predicates:
        by_name.setdefault(item.predicate, []).append(item)

    critical = [
        item
        for item in by_name.get("violates", [])
        if item.arguments and item.arguments[0] == target_serial
    ]
    if critical and not unsupported_target:
        supports["reject"] = (
            max(float(item["decision_weights"]["reject"]) for item in dimensions),
            tuple(row.hypothesis_id for row in critical),
        )

    repairs: list[PredicateHypothesis] = []
    repairs.extend(
        row
        for name in ("unsatisfied", "fails", "missing", "unavailable")
        for row in by_name.get(name, [])
        if target_serial in row.arguments
        or any(
            declaration.arguments and declaration.arguments[-1] == target_serial
            for declaration in predicates
            if set(declaration.arguments) & set(row.arguments)
        )
    )
    if repairs and "reject" not in supports and "unknown" not in supports:
        supports["request_changes"] = (
            max(float(item["decision_weights"]["request_changes"]) for item in dimensions),
            tuple(row.hypothesis_id for row in repairs),
        )

    requires = [row for row in by_name.get("requires", []) if row.arguments[-1:] == (target_serial,)]
    tests = [row for row in by_name.get("tests", []) if row.arguments[-1:] == (target_serial,)]
    dependencies = [
        row for row in by_name.get("depends_on", []) if row.arguments[:1] == (target_serial,)
    ]
    evidence: list[PredicateHypothesis] = []
    complete = bool(requires and tests)
    for declaration in requires:
        status = facts.get(("satisfies", (target_serial, declaration.arguments[0])))
        complete &= status is not None
        if status:
            evidence.extend((declaration, status))
    for declaration in tests:
        status = facts.get(("passes", (declaration.arguments[0],)))
        complete &= status is not None
        if status:
            evidence.extend((declaration, status))
    for declaration in dependencies:
        status = facts.get(("available", (declaration.arguments[1],)))
        complete &= status is not None
        if status:
            evidence.extend((declaration, status))
    if complete and not supports:
        supports["approve"] = (
            max(float(item["decision_weights"]["approve"]) for item in dimensions),
            tuple(dict.fromkeys(row.hypothesis_id for row in evidence)),
        )
    elif not supports:
        supports["unknown"] = (
            max(float(item["decision_weights"]["unknown"]) for item in dimensions),
            tuple(row.hypothesis_id for row in relevant),
        )

    support_rows = tuple(
        (name, weight, evidence_ids)
        for name, (weight, evidence_ids) in sorted(supports.items())
    )
    inventory_hash = digest(
        [(item["source"]["source_id"], item["artifact_sha256"]) for item in artifacts],
        "moth/source-inventory/1",
    )
    base = GroundedProgram(
        "",
        request_id,
        target_serial,
        target_surface,
        tuple(sorted(item["dimension_id"] for item in dimensions)),
        tuple(sorted(predicates, key=lambda item: item.hypothesis_id)),
        tuple(rejected),
        tuple(sorted(derived)),
        tuple(rules),
        tuple(sorted(conflicts)),
        support_rows,
        inventory_hash,
    )
    return replace(
        base,
        program_sha256=digest(
            (
                base.request_id,
                base.target_serial,
                base.dimension_ids,
                base.predicates,
                base.rejected,
                base.derived_atoms,
                base.rules,
                base.conflicts,
                base.decision_support,
                base.source_inventory_sha256,
            ),
            "moth/grounded-program/1",
        ),
    )
