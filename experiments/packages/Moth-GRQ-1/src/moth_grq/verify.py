"""Independent grammar and structural reconstruction for MOTH-GRQ-1."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from typing import Any

from moth.hashing import digest

from .contracts import (
    GroundedConversationProgram,
    GRQProjectionCertificate,
    PropositionRef,
    SignedFact,
    SignedRule,
)

_OBJECT = r"[A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*){0,2}"
_STATE = (
    r"(?!may\b|might\b|could\b|should\b|would\b|possibly\b|probably\b)"
    r"[a-z][a-z0-9_-]*(?:\s+(?!is\b|then\b|and\b)[a-z][a-z0-9_-]*){0,2}"
)


def _norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _prop(obj: str, state: str) -> PropositionRef:
    return PropositionRef(
        obj.strip(),
        state.strip(),
        digest(_norm(obj).encode(), "moth-grq/object/1"),
        digest(_norm(state).encode(), "moth-grq/state/1"),
    )


def _full(pattern: str, text: str):
    return re.fullmatch(r"\s*" + pattern + r"\s*", text, re.IGNORECASE)


def _parse(text: str):
    fact_patterns = (
        (-1, "fact-negative-is-not", rf"(?P<o>{_OBJECT}) is not (?P<s>{_STATE})\."),
        (-1, "fact-negative-false", rf"It is false that (?P<o>{_OBJECT}) is (?P<s>{_STATE})\."),
        (
            -1,
            "fact-negative-evidence",
            rf"According to the current evidence, (?P<o>{_OBJECT}) is not (?P<s>{_STATE})\.",
        ),
        (1, "fact-positive-remains", rf"(?P<o>{_OBJECT}) remains (?P<s>{_STATE})\."),
        (
            1,
            "fact-positive-established",
            rf"It is established that (?P<o>{_OBJECT}) is (?P<s>{_STATE})\.",
        ),
        (
            1,
            "fact-positive-evidence",
            rf"According to the current evidence, (?P<o>{_OBJECT}) is (?P<s>{_STATE})\.",
        ),
        (1, "fact-positive-is", rf"(?P<o>{_OBJECT}) is (?P<s>{_STATE})\."),
    )
    for polarity, construction, pattern in fact_patterns:
        if match := _full(pattern, text):
            return "fact", (_prop(match["o"], match["s"]), polarity, construction)
    conjunction = (
        rf"If (?P<oa>{_OBJECT}) is (?P<na>not )?(?P<sa>{_STATE}) and "
        rf"(?P<ob>{_OBJECT}) is (?P<nb>not )?(?P<sb>{_STATE}), "
        rf"then (?P<oc>{_OBJECT}) is (?P<nc>not )?(?P<sc>{_STATE})\."
    )
    if match := _full(conjunction, text):
        return "rule", (
            (
                (_prop(match["oa"], match["sa"]), -1 if match["na"] else 1),
                (_prop(match["ob"], match["sb"]), -1 if match["nb"] else 1),
            ),
            _prop(match["oc"], match["sc"]),
            -1 if match["nc"] else 1,
            "rule-conjunction",
        )
    one = (
        rf"If (?P<oa>{_OBJECT}) is (?P<na>not )?(?P<sa>{_STATE}), "
        rf"then (?P<ob>{_OBJECT}) is (?P<nb>not )?(?P<sb>{_STATE})\."
    )
    if match := _full(one, text):
        return "rule", (
            ((_prop(match["oa"], match["sa"]), -1 if match["na"] else 1),),
            _prop(match["ob"], match["sb"]),
            -1 if match["nb"] else 1,
            "rule-if",
        )
    whenever = (
        rf"Whenever (?P<oa>{_OBJECT}) is (?P<sa>{_STATE}), "
        rf"(?P<ob>{_OBJECT}) is (?P<sb>{_STATE})\."
    )
    if match := _full(whenever, text):
        return "rule", (
            ((_prop(match["oa"], match["sa"]), 1),),
            _prop(match["ob"], match["sb"]),
            1,
            "rule-whenever",
        )
    implies = (
        rf"(?P<oa>{_OBJECT}) being (?P<sa>{_STATE}) implies that "
        rf"(?P<ob>{_OBJECT}) is (?P<sb>{_STATE})\."
    )
    if match := _full(implies, text):
        return "rule", (
            ((_prop(match["oa"], match["sa"]), 1),),
            _prop(match["ob"], match["sb"]),
            1,
            "rule-implies",
        )
    return None


def _program_hash(program: GroundedConversationProgram) -> str:
    return digest(
        (
            program.request_id,
            program.session_id,
            program.persistent_generation_sha256,
            program.overlay_generation_sha256,
            program.dimension_sha256,
            program.target,
            program.facts,
            program.rules,
            program.rejected,
            program.graph_depth,
            program.source_inventory_sha256,
        ),
        "moth-grq/program/1",
    )


def _graph_depth(rules: list[SignedRule]) -> int:
    nodes = {
        (*proposition.key, polarity)
        for rule in rules
        for proposition, polarity in (
            *rule.premises,
            (rule.consequent, rule.consequent_polarity),
        )
    }
    edges = []
    for rule in rules:
        child = (*rule.consequent.key, rule.consequent_polarity)
        edges.extend(((*proposition.key, polarity), child) for proposition, polarity in rule.premises)
    depth = dict.fromkeys(nodes, 0)
    remaining = set(nodes)
    while remaining:
        ready = sorted(
            node for node in remaining if all(child != node or parent not in remaining for parent, child in edges)
        )
        if not ready:
            raise ValueError("UNSUPPORTED_CYCLE")
        for node in ready:
            remaining.remove(node)
            for parent, child in edges:
                if parent == node:
                    depth[child] = max(depth[child], depth[node] + 1)
    result = max(depth.values(), default=0)
    if result > 8:
        raise ValueError("GRQ_DEPTH_LIMIT")
    return result


def reconstruct(
    expected: GroundedConversationProgram,
    artifacts: list[dict[str, Any]],
) -> GroundedConversationProgram:
    facts, rules, rejected = [], [], []
    for artifact in artifacts:
        source = artifact["source"]
        for sentence in artifact["sentences"]:
            if not sentence["executable"]:
                rejected.append((source["source_id"], sentence["sentence_id"], "sentence_too_long"))
                continue
            parsed = _parse(sentence["text"])
            if parsed is None:
                rejected.append(
                    (source["source_id"], sentence["sentence_id"], "unregistered_construction")
                )
                continue
            if parsed[0] == "fact":
                proposition, polarity, construction = parsed[1]
                base = (
                    proposition,
                    polarity,
                    source["source_id"],
                    sentence["sentence_id"],
                    sentence["char_start"],
                    sentence["char_end"],
                    sentence["byte_start"],
                    sentence["byte_end"],
                    source["authority"],
                    source["independent_source_key"],
                    construction,
                )
                facts.append(SignedFact(digest(base, "moth-grq/fact/1"), *base))
            else:
                premises, consequent, polarity, construction = parsed[1]
                base = (
                    premises,
                    consequent,
                    polarity,
                    source["source_id"],
                    sentence["sentence_id"],
                    sentence["char_start"],
                    sentence["char_end"],
                    sentence["byte_start"],
                    sentence["byte_end"],
                    source["authority"],
                    source["independent_source_key"],
                    construction,
                )
                rules.append(SignedRule(digest(base, "moth-grq/rule/1"), *base))
    rebuilt = replace(
        expected,
        program_sha256="",
        facts=tuple(sorted(facts, key=lambda item: item.fact_id)),
        rules=tuple(sorted(rules, key=lambda item: item.rule_id)),
        rejected=tuple(sorted(rejected)),
        graph_depth=_graph_depth(rules),
    )
    return replace(rebuilt, program_sha256=_program_hash(rebuilt))


def verify_projection(
    program: GroundedConversationProgram,
    artifacts: list[dict[str, Any]],
    field: Any,
    request: Any,
) -> GRQProjectionCertificate:
    failures = []
    rebuilt = reconstruct(program, artifacts)
    if rebuilt.facts != program.facts:
        failures.append("FACT_RECONSTRUCTION_MISMATCH")
    if rebuilt.rules != program.rules:
        failures.append("RULE_RECONSTRUCTION_MISMATCH")
    if rebuilt.rejected != program.rejected:
        failures.append("REJECTION_RECONSTRUCTION_MISMATCH")
    if rebuilt.graph_depth != program.graph_depth:
        failures.append("GRAPH_DEPTH_MISMATCH")
    if rebuilt.program_sha256 != program.program_sha256:
        failures.append("PROGRAM_HASH_MISMATCH")
    if field.generation_sha256 != __import__("parasite_v1.contracts", fromlist=["digest"]).digest(
        field.payload()
    ):
        failures.append("FIELD_HASH_MISMATCH")
    if request.request_sha256 != __import__("parasite_v1.contracts", fromlist=["digest"]).digest(
        request.payload()
    ):
        failures.append("REQUEST_HASH_MISMATCH")
    if request.pinned_generation_sha256 != field.generation_sha256:
        failures.append("REQUEST_FIELD_PIN_MISMATCH")
    target_atoms = [
        atom
        for atom in field.atoms
        if atom.predicate == "holds" and atom.arguments == program.target.key
    ]
    if len(target_atoms) != 1:
        failures.append("TARGET_COVERAGE_MISMATCH")
    if any(atom.predicate == "decision" for atom in field.atoms):
        failures.append("PRE_BEA_DECISION_FORBIDDEN")
    proposition_keys = {program.target.key}
    proposition_keys.update(fact.proposition.key for fact in program.facts)
    for rule in program.rules:
        proposition_keys.add(rule.consequent.key)
        proposition_keys.update(proposition.key for proposition, _ in rule.premises)
    expected_atoms = {
        digest(key, "moth-grq/holds-atom/1") for key in proposition_keys
    }
    expected_atoms.update(
        digest(rule.rule_id, "moth-grq/enabled-atom/1") for rule in program.rules
    )
    actual_atoms = {atom.atom_id for atom in field.atoms}
    if actual_atoms != expected_atoms:
        failures.append("ATOM_INVENTORY_MISMATCH")
    expected_factors = {
        digest(("fact", fact.fact_id), "moth-grq/factor/1")
        for fact in program.facts
    }
    expected_factors.update(
        digest((kind, rule.rule_id), "moth-grq/factor/1")
        for rule in program.rules
        for kind in ("enabled", "implies")
    )
    actual_factors = {factor.factor_id for factor in field.factors}
    if actual_factors != expected_factors:
        failures.append("FACTOR_INVENTORY_MISMATCH")
    factor_map = {factor.factor_id: factor for factor in field.factors}
    for fact in program.facts:
        factor = factor_map.get(digest(("fact", fact.fact_id), "moth-grq/factor/1"))
        expected_outcome = (
            digest(fact.proposition.key, "moth-grq/holds-atom/1"),
            fact.polarity,
        )
        if (
            factor is None
            or factor.operator != "asserts"
            or factor.inputs
            or (factor.outcome.atom_id, factor.outcome.polarity) != expected_outcome
        ):
            failures.append("FACT_LOWERING_MISMATCH")
    for rule in program.rules:
        enabled = digest(rule.rule_id, "moth-grq/enabled-atom/1")
        implication = factor_map.get(
            digest(("implies", rule.rule_id), "moth-grq/factor/1")
        )
        expected_inputs = {(enabled, 1)} | {
            (digest(proposition.key, "moth-grq/holds-atom/1"), polarity)
            for proposition, polarity in rule.premises
        }
        expected_outcome = (
            digest(rule.consequent.key, "moth-grq/holds-atom/1"),
            rule.consequent_polarity,
        )
        if (
            implication is None
            or implication.operator != "all_implies"
            or {(item.atom_id, item.polarity) for item in implication.inputs}
            != expected_inputs
            or (implication.outcome.atom_id, implication.outcome.polarity)
            != expected_outcome
        ):
            failures.append("RULE_LOWERING_MISMATCH")
    if len(field.atoms) > 128 or len(field.factors) > 256:
        failures.append("RESOURCE_LIMIT")
    base = GRQProjectionCertificate(
        "",
        not failures,
        tuple(sorted(set(failures))),
        rebuilt.program_sha256,
        len(field.atoms),
        len(field.factors),
    )
    return replace(
        base,
        certificate_sha256=digest(
            (
                base.verified,
                base.failure_codes,
                base.reconstructed_program_sha256,
                base.atom_count,
                base.factor_count,
            ),
            "moth-grq/projection-certificate/1",
        ),
    )
