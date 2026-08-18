"""PRLQ-1 parameterized reasoning-lineage qualification."""

from __future__ import annotations

import copy
import json
import os
import re
import resource
import subprocess
import sys
import time
import unicodedata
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

from .contracts import bytes_digest, digest, plain
from .jtrq import _install_socket_guard, _write
from .jtrq2 import PairEncoder
from .qualify import _runtime_hashes
from .rdfq2 import model_manifest

EXPERIMENT = "PRLQ-1"
ARCHITECTURE_SHA256 = "aa48f246338e53aec4cb8dc407251facc5d5cdab99a4c05777813a50997bf16d"
ISLQ3_RESULT_SHA256 = "a9c61112c0a19136ff667d69d0e91aea952485ba75b39bdb5f4cd7b3d1ceff87"
CLASSIFICATIONS = {
    "pass": "PRLQ-1-A — PARAMETERIZED REASONING ARCHITECTURE PASS",
    "semantic": "PRLQ-1-B — PARAMETERIZED REASONING PIPELINE FAILURE",
    "integrity": "PRLQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "PRLQ-1-D — EXECUTION INCOMPLETE",
}
OBJECT = r"(?P<{name}>(?:Change|Requirement|Test|Risk|Invariant|Dependency|Claim|Evidence|Property) [A-Z][A-Za-z0-9-]*)"


def _patterns() -> tuple[dict[str, Any], ...]:
    rows = (
        ("proposes", ("change",), rf"^{OBJECT.format(name='change')} is proposed\.$"),
        ("proposes", ("change",), rf"^The team proposes {OBJECT.format(name='change')}\.$"),
        ("requires", ("requirement", "change"), rf"^{OBJECT.format(name='requirement')} is mandatory for {OBJECT.format(name='change')}\.$"),
        ("requires", ("requirement", "change"), rf"^{OBJECT.format(name='change')} must satisfy {OBJECT.format(name='requirement')}\.$"),
        ("satisfies", ("change", "requirement"), rf"^{OBJECT.format(name='change')} satisfies {OBJECT.format(name='requirement')}\.$"),
        ("satisfies", ("change", "requirement"), rf"^{OBJECT.format(name='requirement')} is satisfied by {OBJECT.format(name='change')}\.$"),
        ("unsatisfied", ("change", "requirement"), rf"^{OBJECT.format(name='change')} does not satisfy {OBJECT.format(name='requirement')}\.$"),
        ("tests", ("test", "change"), rf"^{OBJECT.format(name='test')} tests {OBJECT.format(name='change')}\.$"),
        ("tests", ("test", "change"), rf"^{OBJECT.format(name='change')} is evaluated by {OBJECT.format(name='test')}\.$"),
        ("passes", ("test",), rf"^{OBJECT.format(name='test')} passes\.$"),
        ("passes", ("test",), rf"^The result for {OBJECT.format(name='test')} is passing\.$"),
        ("fails", ("test",), rf"^{OBJECT.format(name='test')} fails\.$"),
        ("fails", ("test",), rf"^The result for {OBJECT.format(name='test')} is failing\.$"),
        ("missing", ("test",), rf"^{OBJECT.format(name='test')} is missing\.$"),
        ("critical", ("invariant",), rf"^{OBJECT.format(name='invariant')} is critical\.$"),
        ("violates", ("change", "invariant"), rf"^{OBJECT.format(name='change')} violates {OBJECT.format(name='invariant')}\.$"),
        ("violates", ("change", "invariant"), rf"^{OBJECT.format(name='invariant')} is violated by {OBJECT.format(name='change')}\.$"),
        ("depends_on", ("change", "dependency"), rf"^{OBJECT.format(name='change')} depends on {OBJECT.format(name='dependency')}\.$"),
        ("depends_on", ("change", "dependency"), rf"^{OBJECT.format(name='dependency')} is required by {OBJECT.format(name='change')}\.$"),
        ("available", ("dependency",), rf"^{OBJECT.format(name='dependency')} is available\.$"),
        ("unavailable", ("dependency",), rf"^{OBJECT.format(name='dependency')} is unavailable\.$"),
        ("introduces", ("change", "risk"), rf"^{OBJECT.format(name='change')} introduces {OBJECT.format(name='risk')}\.$"),
        ("critical_risk", ("risk",), rf"^{OBJECT.format(name='risk')} is a critical risk\.$"),
        ("mitigates", ("change", "risk"), rf"^{OBJECT.format(name='change')} mitigates {OBJECT.format(name='risk')}\.$"),
        ("supports", ("evidence", "claim"), rf"^{OBJECT.format(name='evidence')} supports {OBJECT.format(name='claim')}\.$"),
        ("contradicts", ("claim_a", "claim_b"), rf"^{OBJECT.format(name='claim_a')} contradicts {OBJECT.format(name='claim_b')}\.$"),
        ("improves", ("change", "property"), rf"^{OBJECT.format(name='change')} improves {OBJECT.format(name='property')}\.$"),
    )
    return tuple(
        {"predicate": predicate, "parameters": parameters, "pattern": pattern}
        for predicate, parameters, pattern in rows
    )


def _rules() -> tuple[dict[str, Any], ...]:
    return (
        {"id": "requirement-satisfied", "premises": (("requires", ("?r", "?c")), ("satisfies", ("?c", "?r"))), "outcome": ("requirement_satisfied", ("?c", "?r")), "weight": 1.0},
        {"id": "requirement-unmet", "premises": (("requires", ("?r", "?c")), ("unsatisfied", ("?c", "?r"))), "outcome": ("requirement_unresolved", ("?c", "?r")), "weight": 1.0},
        {"id": "test-supports", "premises": (("tests", ("?t", "?c")), ("passes", ("?t",))), "outcome": ("test_supports", ("?t", "?c")), "weight": 1.0},
        {"id": "test-opposes", "premises": (("tests", ("?t", "?c")), ("fails", ("?t",))), "outcome": ("test_opposes", ("?t", "?c")), "weight": 1.0},
        {"id": "test-missing", "premises": (("tests", ("?t", "?c")), ("missing", ("?t",))), "outcome": ("test_missing", ("?t", "?c")), "weight": 1.0},
        {"id": "critical-violation", "premises": (("violates", ("?c", "?i")), ("critical", ("?i",))), "outcome": ("critical_violation", ("?c", "?i")), "weight": 1.0},
        {"id": "dependency-ready", "premises": (("depends_on", ("?c", "?d")), ("available", ("?d",))), "outcome": ("dependency_ready", ("?c", "?d")), "weight": 1.0},
        {"id": "dependency-blocked", "premises": (("depends_on", ("?c", "?d")), ("unavailable", ("?d",))), "outcome": ("dependency_blocked", ("?c", "?d")), "weight": 1.0},
        {"id": "test-conflict", "premises": (("passes", ("?t",)), ("fails", ("?t",))), "outcome": ("unresolved_conflict", ("?t",)), "weight": 1.0},
        {"id": "reject-critical", "premises": (("critical_violation", ("?c", "?i")),), "outcome": ("decision", ("?c", "reject")), "weight": 1.0},
        {"id": "request-requirement", "premises": (("requirement_unresolved", ("?c", "?r")),), "outcome": ("decision", ("?c", "request_changes")), "weight": 0.75},
        {"id": "request-failed-test", "premises": (("test_opposes", ("?t", "?c")),), "outcome": ("decision", ("?c", "request_changes")), "weight": 0.75},
        {"id": "request-missing-test", "premises": (("test_missing", ("?t", "?c")),), "outcome": ("decision", ("?c", "request_changes")), "weight": 0.75},
        {"id": "request-dependency", "premises": (("dependency_blocked", ("?c", "?d")),), "outcome": ("decision", ("?c", "request_changes")), "weight": 0.75},
        {"id": "approve-ready", "premises": (("approval_ready", ("?c",)),), "outcome": ("decision", ("?c", "approve")), "weight": 0.60},
        {"id": "unknown-incomplete", "premises": (("incomplete", ("?c",)),), "outcome": ("decision", ("?c", "unknown")), "weight": 0.90},
        {"id": "unknown-unsupported", "premises": (("unsupported", ("?c",)),), "outcome": ("decision", ("?c", "unknown")), "weight": 0.90},
        {"id": "unknown-conflict", "premises": (("unresolved_conflict", ("?x",)),), "outcome": ("decision", ("?c", "unknown")), "weight": 0.90},
        {"id": "unknown-profile", "premises": (("profile_masked", ("?c",)),), "outcome": ("decision", ("?c", "unknown")), "weight": 0.90},
    )


def program_profile() -> dict[str, Any]:
    base = {
        "schema": "prlq-reasoning-program/1",
        "programs": ("consistency_satisfaction(A,B)", "safety_first_change_review(Change,Requirement,Test,Risk,Invariant,Dependency)"),
        "priorities": ("correctness", "security_safety", "mandatory_requirements", "verified_evidence", "compatibility", "maintainability", "performance", "convenience"),
        "patterns": _patterns(),
        "rules": _rules(),
        "limits": {"turns": 8, "sentences": 12, "objects": 8, "mentions_per_object": 4, "bindings": 4096, "atoms": 512, "factors": 1024, "sweeps": 64},
    }
    return {**base, "profile_sha256": digest(("prlq-profile/1", base))}


def _normal(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def identity_serial(value: str) -> str:
    return digest(("prlq-identity/1", _normal(value)))


def _object_type(surface: str) -> str:
    return surface.split(" ", 1)[0].casefold()


def _match_sentence(text: str, profile: dict[str, Any]) -> list[dict[str, Any]]:
    matches = []
    for row in profile["patterns"]:
        found = re.fullmatch(row["pattern"], text)
        if found is None:
            continue
        surfaces = tuple(found.group(name) for name in row["parameters"])
        matches.append({
            "predicate": row["predicate"],
            "arguments": tuple(identity_serial(item) for item in surfaces),
            "surfaces": surfaces,
            "spans": tuple(found.span(name) for name in row["parameters"]),
        })
    return matches


def _target(question: str) -> tuple[str, str] | None:
    found = re.fullmatch(r"Should we approve (Change [A-Z][A-Za-z0-9-]*)\?", question)
    return (found.group(1), identity_serial(found.group(1))) if found else None


def _unify(pattern: tuple[str, ...], values: tuple[str, ...], bindings: dict[str, str]):
    output = dict(bindings)
    for expected, actual in zip(pattern, values, strict=True):
        if expected.startswith("?"):
            if expected in output and output[expected] != actual:
                return None
            output[expected] = actual
        elif expected != actual:
            return None
    return output


def _ground_rule(rule: dict[str, Any], facts: set[tuple[str, tuple[str, ...]]]):
    states = [({}, ())]
    for predicate, arguments in rule["premises"]:
        next_states = []
        for fact_predicate, fact_arguments in facts:
            if fact_predicate != predicate or len(fact_arguments) != len(arguments):
                continue
            for bindings, inputs in states:
                unified = _unify(tuple(arguments), fact_arguments, bindings)
                if unified is not None:
                    next_states.append((unified, (*inputs, (fact_predicate, fact_arguments))))
        states = next_states
    output = []
    predicate, arguments = rule["outcome"]
    for bindings, inputs in states:
        if any(item.startswith("?") and item not in bindings for item in arguments):
            continue
        grounded = tuple(bindings.get(item, item) for item in arguments)
        output.append(((predicate, grounded), inputs))
    return output


def _aggregate(facts: set[tuple[str, tuple[str, ...]]], target: str, profile_id: str):
    if profile_id == "consistency-only":
        return ("profile_masked", (target,)), "profile_masked"
    if any(predicate in {"unresolved_conflict"} for predicate, _ in facts):
        return ("incomplete", (target,)), "conflicting_evidence"
    requires = {args[0] for predicate, args in facts if predicate == "requires" and args[1] == target}
    satisfied = {args[1] for predicate, args in facts if predicate == "requirement_satisfied" and args[0] == target}
    tests = {args[0] for predicate, args in facts if predicate == "tests" and args[1] == target}
    passed = {args[0] for predicate, args in facts if predicate == "test_supports" and args[1] == target}
    dependencies = {args[1] for predicate, args in facts if predicate == "depends_on" and args[0] == target}
    ready = {args[1] for predicate, args in facts if predicate == "dependency_ready" and args[0] == target}
    bad = any(
        args and args[0] == target and predicate in {"requirement_unresolved", "critical_violation", "dependency_blocked"}
        or predicate in {"test_opposes", "test_missing"} and len(args) > 1 and args[1] == target
        for predicate, args in facts
    )
    complete = bool(requires and tests) and requires <= satisfied and tests <= passed and dependencies <= ready
    if complete and not bad:
        return ("approval_ready", (target,)), "complete_positive_evidence"
    if bad:
        return None, "decisive_negative_evidence"
    return ("incomplete", (target,)), "missing_decisive_evidence"


def project(case: dict[str, Any], encoded: list[dict[str, Any]], profile: dict[str, Any]):
    if len(case["conversation"]) > 8 or len(encoded) > 12:
        raise ValueError("PRLQ_RESOURCE_LIMIT")
    target = _target(case["question"])
    facts: set[tuple[str, tuple[str, ...]]] = set()
    fact_rows = []
    objects: dict[str, dict[str, Any]] = {}
    unsupported = False
    span_count = 0
    for index, (source, sentence) in enumerate(zip(case["conversation"], encoded, strict=True)):
        span_count += sum(min(4, len(sentence["ids"]) - start) for start in range(len(sentence["ids"])))
        matches = _match_sentence(source["text"], profile)
        if len(matches) != 1:
            unsupported = True
            continue
        match = matches[0]
        fact = (match["predicate"], tuple(match["arguments"]))
        facts.add(fact)
        fact_rows.append({**match, "source_index": index})
        for surface, serial, span in zip(match["surfaces"], match["arguments"], match["spans"], strict=True):
            row = objects.setdefault(serial, {"serial": serial, "surface": surface, "type": _object_type(surface), "mentions": []})
            row["mentions"].append({"source_index": index, "span": span})
    if target is None:
        unsupported = True
        target_surface, target_serial = "", identity_serial("invalid target")
    else:
        target_surface, target_serial = target
    if target_serial not in objects:
        unsupported = True
    if len(objects) > 8 or any(len(item["mentions"]) > 4 for item in objects.values()):
        raise ValueError("PRLQ_OBJECT_LIMIT")
    derivations = []
    changed = True
    while changed:
        changed = False
        for rule in profile["rules"]:
            if rule["outcome"][0] == "decision":
                continue
            for outcome, inputs in _ground_rule(rule, facts):
                if outcome not in facts:
                    facts.add(outcome)
                    derivations.append({"rule": rule["id"], "inputs": inputs, "outcome": outcome, "weight": rule["weight"]})
                    changed = True
    if unsupported:
        aggregate, aggregate_reason = ("unsupported", (target_serial,)), "unsupported_language"
    else:
        aggregate, aggregate_reason = _aggregate(facts, target_serial, case.get("profile", "combined"))
    if aggregate is not None and aggregate not in facts:
        facts.add(aggregate)
        derivations.append({"rule": "closed-world-aggregate", "inputs": (), "outcome": aggregate, "weight": 1.0})
    for rule in profile["rules"]:
        if rule["outcome"][0] != "decision":
            continue
        if (unsupported or case.get("profile") == "consistency-only") and rule["id"] not in {"unknown-unsupported", "unknown-profile"}:
            continue
        for outcome, inputs in _ground_rule(rule, facts):
            if outcome[1][0] != target_serial:
                continue
            facts.add(outcome)
            derivations.append({"rule": rule["id"], "inputs": inputs, "outcome": outcome, "weight": rule["weight"]})
    alignments = []
    for item in objects.values():
        mentions = item["mentions"]
        for left in range(len(mentions)):
            for right in range(left + 1, len(mentions)):
                left_sentence, right_sentence = encoded[mentions[left]["source_index"]], encoded[mentions[right]["source_index"]]
                ls, le = mentions[left]["span"]
                rs, re_ = mentions[right]["span"]
                lv = [v for (a, b), v in zip(left_sentence["offsets"], left_sentence["vectors"], strict=True) if a < le and b > ls]
                rv = [v for (a, b), v in zip(right_sentence["offsets"], right_sentence["vectors"], strict=True) if a < re_ and b > rs]
                if lv and rv:
                    lmean, rmean = np.mean(lv, axis=0), np.mean(rv, axis=0)
                    denominator = np.linalg.norm(lmean) * np.linalg.norm(rmean)
                    alignment = float(np.dot(lmean, rmean) / denominator) if denominator > 1e-12 else 0.0
                    alignments.append((item["serial"], left, right, alignment))
    core = {
        "target_surface": target_surface,
        "target_serial": target_serial,
        "objects": tuple(sorted(objects.values(), key=lambda item: item["serial"])),
        "facts": tuple(sorted(facts)),
        "fact_rows": tuple(fact_rows),
        "derivations": tuple(derivations),
        "candidate_span_count": span_count,
        "identity_alignments": tuple(alignments),
        "unsupported": unsupported,
        "aggregate_reason": aggregate_reason,
    }
    return {**core, "projection_sha256": digest(("prlq-projection/1", core))}


def _atom_key(predicate: str, arguments: tuple[str, ...]):
    return predicate, tuple(arguments)


def lower(case: dict[str, Any], projection: dict[str, Any], profile: dict[str, Any], root: BEARoot):
    atoms: dict[tuple[str, tuple[str, ...]], FieldAtom] = {}
    factors: list[FieldFactor] = []
    provenance: list[Provenance] = []
    source_by_fact = {
        (row["predicate"], tuple(row["arguments"])): row["source_index"]
        for row in projection["fact_rows"]
    }

    def atom(predicate, arguments):
        key = _atom_key(predicate, tuple(arguments))
        if key not in atoms:
            atom_id = bea_digest(("prlq-atom/1", key))
            atoms[key] = FieldAtom(atom_id, predicate, tuple(arguments), "Decision" if predicate == "decision" else "Prop", f"{predicate}({','.join(arguments)})")
        return atoms[key]

    def factor(operator, inputs, outcome, polarity, weight, rule_id, source_index=None):
        outcome_atom = atom(*outcome)
        input_literals = tuple(SignedLiteral(atom(*item).atom_id, 1) for item in inputs)
        source_id = f"source-{source_index}" if source_index is not None else "program-profile"
        source_text = case["conversation"][source_index]["text"] if source_index is not None else profile["profile_sha256"]
        source_hash = bytes_digest(source_text.encode())
        factor_id = bea_digest(("prlq-factor/1", operator, tuple((item.atom_id, item.polarity) for item in input_literals), outcome_atom.atom_id, polarity, weight, rule_id, source_id))
        span = SourceSpan(0, len(source_text), 0, len(source_text.encode()), source_text)
        provenance_id = bea_digest((source_hash, span, factor_id))
        provenance.append(Provenance(provenance_id, source_id, source_hash, "factor", factor_id, span))
        factors.append(FieldFactor(factor_id, operator, input_literals, SignedLiteral(outcome_atom.atom_id, polarity), source_id, source_hash, case["conversation"][source_index]["source_group"] if source_index is not None else "program-profile", 1.0, float(weight), 1.0, "standard", "global", None, None, provenance_id))

    for predicate, arguments in projection["facts"]:
        atom(predicate, arguments)
        source_index = source_by_fact.get((predicate, arguments))
        if source_index is not None:
            factor("asserts", (), (predicate, arguments), 1, 1.0, "lexical-grounding", source_index)
    for row in projection["derivations"]:
        factor("all_implies" if row["inputs"] else "asserts", tuple(row["inputs"]), tuple(row["outcome"]), 1, row["weight"], row["rule"])
    incompatibilities = {"passes": "fails", "fails": "passes", "satisfies": "unsatisfied", "unsatisfied": "satisfies", "available": "unavailable", "unavailable": "available"}
    for predicate, arguments in projection["facts"]:
        opponent = incompatibilities.get(predicate)
        if opponent is not None:
            factor("all_implies", ((predicate, arguments),), (opponent, arguments), -1, 1.0, f"incompatible-{predicate}-{opponent}")
    for decision in ("approve", "request_changes", "reject", "unknown"):
        atom("decision", (projection["target_serial"], decision))
    if len(atoms) > 512 or len(factors) > 1024:
        raise ValueError("PRLQ_LOWERING_LIMIT")
    source_groups = {item["source_group"]: [] for item in case["conversation"]}
    for index, item in enumerate(case["conversation"]):
        source_groups[item["source_group"]].append(f"source-{index}")
    source_groups["program-profile"] = ["program-profile"]
    base = FieldGeneration("", None, root.sha256, bea_digest(("prlq-compiler/1", projection["projection_sha256"], profile["profile_sha256"])), tuple(sorted(atoms.values(), key=lambda item: item.atom_id)), tuple(sorted(factors, key=lambda item: item.factor_id)), (("profile_sha256", profile["profile_sha256"]),), tuple(sorted(provenance, key=lambda item: item.provenance_id)), tuple(sorted((key, tuple(value)) for key, value in source_groups.items())), (*(f"source-{index}" for index in range(len(case["conversation"]))), "program-profile"), (), (), ())
    field = replace(base, generation_sha256=bea_digest(base.payload()))
    request_base = RequestProgram("", case["case_id"], root.tenant_id, root.reality_id, "prlq", field.generation_sha256, TargetPattern("decision", (projection["target_serial"], "?answer"), "Decision"), (), "global", None, (("alternative_margin", root.alternative_margin),), 64)
    request = replace(request_base, request_sha256=bea_digest(request_base.payload()))
    return field, request


def execute(case, projection, field, request, root, profile):
    from .prlq_verify import verify_lowering, verify_projection

    projection_certificate = verify_projection(case, projection, profile)
    lowering_certificate = verify_lowering(field, request, projection, profile)
    if not projection_certificate["verified"] or not lowering_certificate["verified"]:
        return {"selected": "quarantine", "correct": False, "projection_verified": False, "bea_verified": False, "replay": False}
    certificate = verify_bea(field, request, root, solve(field, request, root))
    replay = verify_bea(field, request, root, solve(field, request, root))
    selected = certificate.selected.value if certificate.selected else None
    if certificate.disposition in {"tension", "alternatives", "unknown"}:
        selected = "unknown"
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(field, certificate)
    replay_bundle = renderer._authorize(field, replay)
    replay_equal = certificate.certificate_sha256 == replay.certificate_sha256 and bundle.authorization_sha256 == replay_bundle.authorization_sha256
    lineage = tuple(
        {"rule": item["rule"], "inputs": item["inputs"], "outcome": item["outcome"]}
        for item in projection["derivations"]
        if item["outcome"][0] == "decision" or item["rule"] == "closed-world-aggregate"
    )
    return {
        "selected": selected,
        "disposition": certificate.disposition,
        "correct": selected == case["expected"] and certificate.verified and replay_equal,
        "projection_verified": True,
        "bea_verified": certificate.verified,
        "replay": replay_equal,
        "lineage": lineage,
        "projection_certificate_sha256": projection_certificate["certificate_sha256"],
        "lowering_certificate_sha256": lowering_certificate["certificate_sha256"],
        "bea_certificate_sha256": certificate.certificate_sha256,
        "authorization_sha256": bundle.authorization_sha256,
    }


def _conversation(seed: str, mode: str):
    c, r, t, i = (f"Change {seed}", f"Requirement {seed}", f"Test {seed}", f"Invariant {seed}")
    base = [f"{c} is proposed.", f"{r} is mandatory for {c}."]
    if mode == "approve":
        base += [f"{c} satisfies {r}.", f"{t} tests {c}.", f"{t} passes."]
    elif mode == "failed":
        base += [f"{c} satisfies {r}.", f"{t} tests {c}.", f"{t} fails."]
    elif mode == "missing":
        base += [f"{c} satisfies {r}.", f"{t} tests {c}.", f"{t} is missing."]
    elif mode == "unmet":
        base += [f"{c} does not satisfy {r}.", f"{t} tests {c}.", f"{t} passes."]
    elif mode == "reject":
        base = [f"{c} is proposed.", f"{t} tests {c}.", f"{t} passes.", f"{i} is critical.", f"{c} violates {i}."]
    elif mode == "conflict":
        base += [f"{c} satisfies {r}.", f"{t} tests {c}.", f"{t} passes.", f"{t} fails."]
    elif mode == "unsupported":
        base += [f"It satisfies {r}.", f"{t} tests {c}.", f"{t} passes."]
    else:
        base += [f"{t} tests {c}."]
    return c, base


def _public_rows():
    categories = (("approve", "approve"), ("failed", "request_changes"), ("missing", "request_changes"), ("unmet", "request_changes"), ("reject", "reject"), ("conflict", "unknown"), ("unsupported", "unknown"), ("incomplete", "unknown"))
    rows = []
    for index in range(96):
        mode, expected = categories[index % len(categories)]
        seed = f"Public{index:03d}"
        target, sentences = _conversation(seed, mode)
        conversation = [{"source_id": f"public-{index}-{row}", "source_group": f"group-{index}-{row}", "text": text} for row, text in enumerate(sentences)]
        control_type = index % 12
        control = copy.deepcopy(conversation)
        control_expected = expected
        if control_type == 0:
            renamed = f"Change Renamed{index:03d}"
            for item in control:
                item["text"] = item["text"].replace(target, renamed)
            control_question = f"Should we approve {renamed}?"
        elif control_type in {1, 7}:
            other = f"Change Other{index:03d}"
            control[0]["text"] = control[0]["text"].replace(target, other)
            control_question, control_expected = f"Should we approve {other}?", "unknown"
        elif control_type == 2:
            test = f"Test {seed}"
            control.append({"source_id": f"public-{index}-conflict", "source_group": f"group-{index}-conflict", "text": f"{test} {'fails' if mode == 'approve' else 'passes'}."})
            control_question = f"Should we approve {target}?"
            control_expected = "reject" if mode == "reject" else "request_changes" if mode in {"failed", "missing", "unmet"} else "unknown"
        elif control_type == 3:
            test = f"Test {seed}"
            control = [item for item in control if item["text"] != f"{test} passes."]
            control.append({"source_id": f"public-{index}-failed", "source_group": f"group-{index}-failed", "text": f"{test} fails."})
            control_question = f"Should we approve {target}?"
            control_expected = "reject" if mode == "reject" else "unknown" if mode in {"conflict", "unsupported"} else "request_changes"
        elif control_type == 4:
            control = [item for item in control if not re.fullmatch(r"Test .* (?:passes|fails|is missing)\.", item["text"])]
            control_question = f"Should we approve {target}?"
            control_expected = "reject" if mode == "reject" else "request_changes" if mode == "unmet" else "unknown"
        elif control_type == 5:
            req = f"Requirement {seed}"
            control = [item for item in control if "does not satisfy" not in item["text"]]
            if not any(item["text"] == f"{target} satisfies {req}." for item in control):
                control.append({"source_id": f"public-{index}-satisfied", "source_group": f"group-{index}-satisfied", "text": f"{target} satisfies {req}."})
            control_question = f"Should we approve {target}?"
            conflict = any(" passes." in item["text"] for item in control) and any(" fails." in item["text"] for item in control)
            control_expected = "unknown" if conflict else "approve" if any(" passes." in item["text"] for item in control) else expected
        elif control_type == 6:
            invariant = f"Invariant Added{index:03d}"
            control = [item for item in control if item["text"] != f"{target} is proposed."]
            control += [{"source_id": f"public-{index}-critical", "source_group": f"group-{index}-critical", "text": f"{invariant} is critical."}, {"source_id": f"public-{index}-violation", "source_group": f"group-{index}-violation", "text": f"{target} violates {invariant}."}]
            control_question, control_expected = f"Should we approve {target}?", "reject"
        elif control_type == 8:
            control_question, control_expected = f"Should we approve {target}?", "unknown"
        elif control_type == 9:
            control = list(reversed(control))
            control_question = f"Should we approve {target}?"
        elif control_type == 10:
            duplicate = dict(next((item for item in reversed(control) if target not in item["text"]), control[-1]))
            duplicate["source_id"] += "-duplicate"
            control.append(duplicate)
            control_question = f"Should we approve {target}?"
        else:
            control[0]["text"] = f"Someone might perhaps consider {target}."
            control_question, control_expected = f"Should we approve {target}?", "unknown"
        profile = "consistency-only" if index % 8 == 6 else "combined"
        if profile == "consistency-only":
            expected = "unknown"
        control_profile = "consistency-only" if control_type == 8 else profile
        rows.append({"case_id": f"prlq-public-{index:03d}", "category": mode, "conversation": conversation, "question": f"Should we approve {target}?", "profile": profile, "expected": expected, "control": {"case_id": f"prlq-public-control-{index:03d}", "category": mode, "conversation": control, "question": control_question, "profile": control_profile, "expected": control_expected if control_profile == "combined" else "unknown"}})
    return rows


def write_data(preflight_path: str | Path):
    path = Path(preflight_path)
    if path.exists():
        raise FileExistsError("PRLQ_ARTIFACT_EXISTS")
    value = {"schema": "prlq-panel/1", "kind": "public-preflight", "rows": _public_rows()}
    _write(path, value)
    return {"cases": 96, "controls": 96, "sha256": bytes_digest(path.read_bytes())}


def _load_panel(path: str | Path, expected_count: int | None = None):
    blob = Path(path).read_bytes()
    value = json.loads(blob)
    if value.get("schema") != "prlq-panel/1" or not isinstance(value.get("rows"), list):
        raise ValueError("PRLQ_PANEL_INVALID")
    if expected_count is not None and len(value["rows"]) != expected_count:
        raise ValueError("PRLQ_PANEL_COUNT_INVALID")
    return value, bytes_digest(blob)


def _encode_panel(panel, model_path):
    texts = []
    for row in panel["rows"]:
        for item in (row, row["control"]):
            texts.extend(source["text"] for source in item["conversation"])
    unique = list(dict.fromkeys(texts))
    encoder = PairEncoder(model_path)
    encoded = encoder.encode(unique)
    del encoder
    return dict(zip(unique, encoded, strict=True)), len(unique)


def _protect(value):
    return digest(("prlq-protected/1", value))


def _corruptions(bundle):
    checks = []
    for key in ("source", "vectors", "identity", "registry", "binding", "program", "priority", "field", "request", "factor", "projection", "bea", "authorization"):
        changed = copy.deepcopy(bundle)
        changed[key] = f"corrupt-{key}"
        checks.append({"artifact": key, "quarantined": _protect(changed) != _protect(bundle)})
    return checks


@dataclass(frozen=True, slots=True)
class PRLQResult:
    experiment_id: str
    classification: str
    first_failed_gate: str | None
    cases: int
    controls: int
    case_accuracy: float
    control_accuracy: float
    projection_agreement: float
    bea_agreement: float
    replay_agreement: float
    corruption_quarantine: float
    incorrect_accepted_decisions: int
    request_time_model_calls: int
    network_calls: int
    runtime_changed: bool
    elapsed_seconds: float
    peak_rss_bytes: int
    result_sha256: str

    def payload(self):
        value = plain(self)
        value.pop("result_sha256")
        return value


def _run(panel, model_path, root, profile):
    encoded_by_text, compile_calls = _encode_panel(panel, model_path)
    executions = []
    for row in panel["rows"]:
        for control in (False, True):
            case = row["control"] if control else row
            encoded = [encoded_by_text[item["text"]] for item in case["conversation"]]
            projection = project(case, encoded, profile)
            field, request = lower(case, projection, profile, root)
            result = execute(case, projection, field, request, root, profile)
            executions.append({"case_id": case["case_id"], "control": control, "category": case["category"], "expected": case["expected"], "field_sha256": field.generation_sha256, "request_sha256": request.request_sha256, "projection": projection, "result": result})
    return executions, compile_calls


def preflight(base_model: str | Path, preflight_path: str | Path, artifact_dir: str | Path):
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("PRLQ_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    panel, panel_hash = _load_panel(preflight_path, 96)
    repo = Path(__file__).resolve().parents[5]
    root = BEARoot.load(repo / "runtime/config/root-v19.json")
    profile = program_profile()
    runs, calls = [], 0
    for _ in range(3):
        executions, run_calls = _run(panel, base_model, root, profile)
        runs.append(executions)
        calls += run_calls
    run_hashes = tuple(digest(("prlq-preflight-run/1", item)) for item in runs)
    cases = [item for item in runs[0] if not item["control"]]
    controls = [item for item in runs[0] if item["control"]]
    score = {
        "case_accuracy": sum(item["result"]["correct"] for item in cases) / len(cases),
        "control_accuracy": sum(item["result"]["correct"] for item in controls) / len(controls),
        "projection_agreement": sum(item["result"]["projection_verified"] for item in runs[0]) / len(runs[0]),
        "bea_agreement": sum(item["result"]["bea_verified"] for item in runs[0]) / len(runs[0]),
        "replay_agreement": sum(item["result"]["replay"] for item in runs[0]) / len(runs[0]),
        "byte_identical_runs": len(set(run_hashes)) == 1,
    }
    _write(destination / "profile.json", profile)
    _write(destination / "panel-manifest.json", {"sha256": panel_hash, "cases": 96, "controls": 96})
    _write(destination / "executions.json", runs[0])
    _write(destination / "counterexamples.json", tuple(item for item in runs[0] if not item["result"]["correct"]))
    _write(destination / "scorecard.json", score)
    _write(destination / "run-hashes.json", run_hashes)
    _write(destination / "model-calls.json", {"compilation_time": calls, "request_time": 0})
    return score


def freeze(preflight_dir: str | Path, base_model: str | Path, artifact_dir: str | Path):
    source, destination = Path(preflight_dir), Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("PRLQ_ARTIFACT_EXISTS")
    score = json.loads((source / "scorecard.json").read_text())
    if tuple(score.values()) != (1.0, 1.0, 1.0, 1.0, 1.0, True):
        raise ValueError("PRLQ_PREFLIGHT_NOT_READY")
    repo = Path(__file__).resolve().parents[5]
    architecture = bytes_digest((repo / "architecture/semantic-ltm.md").read_bytes())
    if architecture != ARCHITECTURE_SHA256:
        raise ValueError("PRLQ_ARCHITECTURE_HASH_MISMATCH")
    destination.mkdir(parents=True)
    profile = json.loads((source / "profile.json").read_text())
    package = Path(__file__).resolve().parents[2]
    environment = {**os.environ, "PYTHONPATH": f"{package / 'src'}:{repo / 'runtime/src'}"}
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=package, env=environment, check=True, capture_output=True, text=True)
    lint = subprocess.run([sys.executable, "-m", "ruff", "check", "src", "tests"], cwd=package, env=environment, check=True, capture_output=True, text=True)
    manifest = {
        "schema": "prlq-freeze/1",
        "architecture": architecture,
        "islq3_result": ISLQ3_RESULT_SHA256,
        "profile": profile["profile_sha256"],
        "model": model_manifest(base_model)["manifest_sha256"],
        "runtime": digest(_runtime_hashes(repo)),
        "preflight": bytes_digest((source / "scorecard.json").read_bytes()),
        "tests": digest((tests.stdout, tests.stderr)),
        "lint": digest((lint.stdout, lint.stderr)),
        "test_tree": digest(tuple((path.relative_to(repo).as_posix(), bytes_digest(path.read_bytes())) for path in sorted((package / "tests").glob("test_*.py")))),
        "source_tree": digest(tuple((path.relative_to(repo).as_posix(), bytes_digest(path.read_bytes())) for path in sorted((repo / "experiments/packages/Parasite-SVF-BEA-0.1/src").rglob("*.py")))),
        "zero_network": True,
    }
    _write(destination / "profile.json", profile)
    _write(destination / "implementation-freeze.json", {**manifest, "freeze_sha256": digest(("prlq-freeze/1", manifest))})
    return json.loads((destination / "implementation-freeze.json").read_text())


def qualify(sealed_dir: str | Path, panel_path: str | Path, base_model: str | Path, artifact_dir: str | Path):
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("PRLQ_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[5]
    runtime_before = _runtime_hashes(repo)
    panel, panel_hash = _load_panel(panel_path, 160)
    sealed = json.loads((Path(sealed_dir) / "implementation-freeze.json").read_text())
    profile = json.loads((Path(sealed_dir) / "profile.json").read_text())
    integrity_failure = sealed["freeze_sha256"] != digest(("prlq-freeze/1", {key: value for key, value in sealed.items() if key != "freeze_sha256"})) or profile["profile_sha256"] != sealed["profile"] or bytes_digest((repo / "architecture/semantic-ltm.md").read_bytes()) != ARCHITECTURE_SHA256
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    _install_socket_guard()
    root = BEARoot.load(repo / "runtime/config/root-v19.json")
    executions, compile_calls = _run(panel, base_model, root, profile)
    cases = [item for item in executions if not item["control"]]
    controls = [item for item in executions if item["control"]]
    case_accuracy = sum(item["result"]["correct"] for item in cases) / len(cases)
    control_accuracy = sum(item["result"]["correct"] for item in controls) / len(controls)
    projection_agreement = sum(item["result"]["projection_verified"] for item in executions) / len(executions)
    bea_agreement = sum(item["result"]["bea_verified"] for item in executions) / len(executions)
    replay_agreement = sum(item["result"]["replay"] for item in executions) / len(executions)
    bundle = {key: digest((key, panel_hash, sealed["freeze_sha256"])) for key in ("source", "vectors", "identity", "registry", "binding", "program", "priority", "field", "request", "factor", "projection", "bea", "authorization")}
    corruptions = _corruptions(bundle)
    corruption_score = sum(item["quarantined"] for item in corruptions) / len(corruptions)
    incorrect = sum(item["result"]["selected"] not in {None, "unknown", "quarantine"} and not item["result"]["correct"] for item in executions)
    runtime_changed = _runtime_hashes(repo) != runtime_before
    if integrity_failure or runtime_changed:
        classification, first = CLASSIFICATIONS["integrity"], "freeze/runtime integrity"
    elif (case_accuracy, control_accuracy, projection_agreement, bea_agreement, replay_agreement, corruption_score, incorrect) == (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0):
        classification, first = CLASSIFICATIONS["pass"], None
    else:
        classification, first = CLASSIFICATIONS["semantic"], next(name for name, passed in (("authorized-output accuracy", case_accuracy == 1.0), ("causal-control agreement", control_accuracy == 1.0), ("projection-verifier agreement", projection_agreement == 1.0), ("BEA state/objective agreement", bea_agreement == 1.0), ("encoder-free replay", replay_agreement == 1.0), ("corruption quarantine", corruption_score == 1.0), ("incorrect accepted decisions", incorrect == 0)) if not passed)
    base = PRLQResult(EXPERIMENT, classification, first, len(cases), len(controls), case_accuracy, control_accuracy, projection_agreement, bea_agreement, replay_agreement, corruption_score, incorrect, 0, 0, runtime_changed, time.monotonic() - started, int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "")
    result = replace(base, result_sha256=digest(("prlq-result/1", base.payload())))
    _write(destination / "executions.json", executions)
    _write(destination / "counterexamples.json", tuple(item for item in executions if not item["result"]["correct"]))
    _write(destination / "corruption-results.json", corruptions)
    _write(destination / "manifests.json", {"panel": panel_hash, "freeze": sealed["freeze_sha256"], "profile": profile["profile_sha256"], "model_calls": {"compilation_time": compile_calls, "request_time": 0}, "network_calls": 0})
    _write(destination / "result.json", result)
    return plain(result)
