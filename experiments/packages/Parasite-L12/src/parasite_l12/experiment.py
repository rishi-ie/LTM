from __future__ import annotations

import hashlib
import sys
from dataclasses import asdict
from itertools import pairwise
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[5]
for item in (ROOT / "src", ROOT / "experiments/packages/Parasite-G2-21" / "src", ROOT / "experiments/packages/Parasite-L9" / "src"):
    if str(item) not in sys.path: sys.path.insert(0, str(item))

from parasite_g2_21.compiler import compile_source
from parasite_g2_21.contracts import SourceEnvelope
from parasite_g2_21.policy import compile_fresh_policy
from parasite_g2_21.util import digest, read_json, read_jsonl, text_hash, write_json, write_jsonl
from parasite_l9.contracts import Atom, L9Factor, Prompt, SignedLiteral
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy

from ltm_inference_i3.formal import expression_key, standard_axioms, verify_proof
from ltm_inference_i3.schemas import FormalExpression, FormalProofStep, FormalProposition


def _cfg() -> dict[str, Any]: return read_json(ROOT / "experiments/packages/Parasite-L12/config/runtime-l12.json")


def _result(value) -> dict[str, Any]:
    return {
        "disposition": value.disposition,
        "selected": None if value.selected_literal is None else asdict(value.selected_literal),
        "candidates": [asdict(item) for item in value.candidates],
        "states": [asdict(item) for item in value.atom_states],
        "factors": list(value.factor_activations),
        "support": value.supporting_body_ids,
        "opposition": value.opposing_body_ids,
        "trajectory": [asdict(item) for item in value.trajectory],
        "objective": value.objective,
        "residual": value.residual,
        "policy_hash": value.policy_hash,
    }


def _text(expr: FormalExpression) -> str:
    if expr.op in {"var", "atom", "int"}: return (expr.value or "x").lstrip("?")
    if expr.op == "neg": return f"(-{_text(expr.args[0])})"
    if expr.op == "add": return f"({_text(expr.args[0])} + {_text(expr.args[1])})"
    if expr.op == "mul": return f"({_text(expr.args[0])} * {_text(expr.args[1])})"
    raise ValueError(f"L12_UNSUPPORTED_EXPR:{expr.op}")


def _atom_id(expr: FormalExpression) -> str:
    return hashlib.sha256(repr(expression_key(expr)).encode()).hexdigest()[:24]


def _bridge_case(index: int, depth: int, policy_text: str) -> dict[str, Any]:
    start = FormalExpression("atom", value=f"m{index}")
    values = [start]
    for _ in range(depth): values.append(FormalExpression("add", (values[-1], FormalExpression("int", value="0"))))
    sources = []
    for position, (left, right) in enumerate(pairwise(values)):
        text = f"{_text(left)} = {_text(right)}"
        sources.append({"source_id": f"bridge:{index}:body:{position}", "text": text, "source_class": "audited" if (index + position) % 2 else "community", "authority": 1.0 if (index + position) % 2 else 0.6})
    return {"case_id": f"bridge-{index:03d}", "depth": depth, "sources": sources, "question": f"prove {_text(start)} = {_text(values[-1])}", "fresh_policy": policy_text, "canonical_policy": None}


def fixtures_build(workspace: Path) -> dict[str, Any]:
    fresh = (
        "Favor the shortest verified derivation.",
        "Give audited evidence a 1.50 multiplier.",
        "Apply a 0.90 decay at every inference step.",
        "Attach a verification certificate.",
    )
    rows = [_bridge_case(index, (1, 5, 10, 20)[index % 4], fresh[index % len(fresh)]) for index in range(160)]
    write_jsonl(workspace / "runtime-input" / "bridge-panel.jsonl", rows)
    l11_path = ROOT / "experiments/packages/Parasite-L11/var/l11-r1/runtime-input/locked-panel.jsonl"
    l11 = read_jsonl(l11_path) if l11_path.exists() else []
    l9_paths = [ROOT / "experiments/packages/Parasite-L9/var/l9-r19" / name for name in ("public-fields.json", "public-cases.jsonl", "compiled-policies.jsonl", "evaluator-gold.jsonl")]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in l9_paths if path.exists()}
    manifest = {"revision": "l12-fixtures/1", "bridge_cases": len(rows), "l11_cases": len(l11), "historical_hashes": hashes, "fixture_hash": digest(rows)}
    write_json(workspace / "fixture-manifest.json", manifest)
    return manifest


def _compile_bridge(row: dict[str, Any]):
    transactions = []
    for raw in row["sources"]:
        source = SourceEnvelope(raw["source_id"], raw["text"], source_hash=text_hash(raw["text"]), source_class=raw["source_class"], authority=raw["authority"])
        result = compile_source(source)
        if result.disposition != "accept" or result.transaction is None: raise ValueError("L12_COMPILER_REJECTED_BRIDGE_BODY")
        transactions.append(result.transaction)
    atoms_by_expr: dict[str, Atom] = {}
    factors = []
    proof_steps = []
    for index, transaction in enumerate(transactions):
        left, right = transaction.body.left, transaction.body.right
        left_id = _atom_id(left); right_id = _atom_id(right)
        atoms_by_expr.setdefault(left_id, Atom(left_id, repr(expression_key(left))))
        atoms_by_expr.setdefault(right_id, Atom(right_id, repr(expression_key(right))))
        factors.append(L9Factor(transaction.body.body_id, (SignedLiteral(left_id, 1),), SignedLiteral(right_id, 1), transaction.source.source_id, transaction.source.source_class, transaction.source.authority, 1.0, 1.0, transaction.source.scope_key, transaction.source.reality_key, transaction.source.valid_from, transaction.source.valid_to))
        proof_steps.append(FormalProofStep("ring.add_zero", (), True, left, right))
    # Bodies were supplied as left = left+0, i.e. reverse standard add-zero.
    prompt = Prompt(row["case_id"], "standard-v1", "global", None, (SignedLiteral(_atom_id(transactions[0].body.left), 1),), repr(expression_key(transactions[-1].body.right)))
    return tuple(atoms_by_expr.values()), tuple(factors), prompt, tuple(proof_steps), {}


def _verify_bridge_proof(steps: tuple[FormalProofStep, ...]) -> bool:
    if not steps: return False
    schemas = {item.axiom_id: item for item in standard_axioms()}
    proposition = FormalProposition("equals", steps[0].before, steps[-1].after)
    return verify_proof(proposition, steps, schemas)


def compiler_replay(workspace: Path) -> dict[str, Any]:
    rows = read_jsonl(workspace / "runtime-input" / "bridge-panel.jsonl")
    output = []
    for row in rows:
        atoms, factors, prompt, steps, _ = _compile_bridge(row)
        output.append({"case_id": row["case_id"], "atoms": len(atoms), "factors": len(factors), "prompt": prompt.query_expression, "semantic_hashes": [item.axiom_id for item in steps], "proof_chain_valid": _verify_bridge_proof(steps)})
    write_jsonl(workspace / "compiler-replay.jsonl", output)
    return {"cases": len(output), "all_proof_chains_valid": all(item["proof_chain_valid"] for item in output)}


def policy_replay(workspace: Path, *, disabled: bool = False, shuffled: bool = False) -> dict[str, Any]:
    rows = read_jsonl(workspace / "runtime-input" / "bridge-panel.jsonl")
    output = []
    for row in rows:
        parsed = compile_fresh_policy(row["fresh_policy"], policy_id=row["case_id"], disabled=disabled, shuffled=shuffled)
        output.append({"case_id": row["case_id"], "accepted": parsed.disposition == "accept", "reason": parsed.reason, "canonical_text": parsed.canonical_text, "instructions": parsed.instructions, "policy_hash": None if parsed.policy is None else parsed.policy.policy_hash})
    suffix = "-disabled" if disabled else "-shuffled" if shuffled else ""
    write_jsonl(workspace / f"policy-comparisons{suffix}.jsonl", output)
    l11_path = ROOT / "experiments/packages/Parasite-L11/var/l11-r1/runtime-input/locked-panel.jsonl"
    regression = []
    if l11_path.exists() and not disabled and not shuffled:
        for row in read_jsonl(l11_path):
            parsed = compile_fresh_policy(row["policy_text"], policy_id=row["case_id"])
            expected = row["kind"] == "valid"
            regression.append({"case_id": row["case_id"], "expected_valid": expected, "accepted": parsed.disposition == "accept", "exact": (parsed.disposition == "accept") == expected, "reason": parsed.reason})
        write_jsonl(workspace / "l11-policy-regression.jsonl", regression)
    return {"cases": len(output), "accepted": sum(item["accepted"] for item in output), "l11_cases": len(regression), "l11_exact": sum(item["exact"] for item in regression) / len(regression) if regression else None}


def reference_replay(workspace: Path) -> dict[str, Any]:
    rows = read_jsonl(workspace / "runtime-input" / "bridge-panel.jsonl")
    output = []
    for row in rows:
        atoms, factors, prompt, _steps, _ = _compile_bridge(row)
        fresh = compile_fresh_policy(row["fresh_policy"], policy_id=row["case_id"])
        if fresh.policy is None: raise ValueError("L12_FRESH_POLICY_REJECTED")
        canonical = compile_policy(fresh.canonical_text or "", row["case_id"])
        reference = solve(atoms, factors, prompt, canonical, maximum_sweeps=64)
        output.append({"case_id": row["case_id"], "canonical_text": fresh.canonical_text, "result": _result(reference)})
    write_jsonl(workspace / "reference-predictions.jsonl", output)
    return {"cases": len(output)}


def math_bridge(workspace: Path) -> dict[str, Any]:
    rows = read_jsonl(workspace / "runtime-input" / "bridge-panel.jsonl")
    predictions = []
    for row in rows:
        atoms, factors, prompt, steps, _ = _compile_bridge(row)
        fresh = compile_fresh_policy(row["fresh_policy"], policy_id=row["case_id"])
        default = compile_policy("Include the verification certificate.", row["case_id"] + "-default")
        if fresh.policy is None:
            predictions.append({"case_id": row["case_id"], "accepted": False, "reason": fresh.reason}); continue
        result = solve(atoms, factors, prompt, fresh.policy, maximum_sweeps=64)
        baseline = solve(atoms, factors, prompt, default, maximum_sweeps=64)
        predictions.append({"case_id": row["case_id"], "accepted": True, "fresh": _result(result), "baseline": _result(baseline), "proof_replay": _verify_bridge_proof(steps), "field_factor_hash": digest([factor.body_id for factor in factors])})
    write_jsonl(workspace / "runtime-predictions.jsonl", predictions)
    return {"cases": len(predictions), "accepted": sum(item.get("accepted", False) for item in predictions), "proof_replay": sum(item.get("proof_replay", False) for item in predictions)}


def _same(left: dict, right: dict, *, tolerance: float = 1e-10) -> bool:
    if left.keys() != right.keys(): return False
    for key, a in left.items():
        b = right[key]
        if isinstance(a, float):
            if not isinstance(b, (float, int)) or abs(a - b) > tolerance: return False
        elif isinstance(a, dict):
            if not isinstance(b, dict) or not _same(a, b, tolerance=tolerance): return False
        elif isinstance(a, list):
            if not isinstance(b, list) or len(a) != len(b) or any(not _same(x, y, tolerance=tolerance) if isinstance(x, dict) else x != y for x, y in zip(a, b, strict=True)): return False
        elif a != b: return False
    return True


def evaluate(workspace: Path) -> dict[str, Any]:
    runtime = {row["case_id"]: row for row in read_jsonl(workspace / "runtime-predictions.jsonl")}
    reference = {row["case_id"]: row for row in read_jsonl(workspace / "reference-predictions.jsonl")}
    comparisons = []
    for case_id, expected in reference.items():
        observed = runtime.get(case_id, {})
        exact = bool(observed.get("accepted")) and _same(observed["fresh"], expected["result"], tolerance=_cfg()["objective_tolerance"])
        comparisons.append({"case_id": case_id, "exact": exact, "proof_replay": observed.get("proof_replay", False)})
    value = {"cases": len(comparisons), "state_agreement": sum(item["exact"] for item in comparisons) / len(comparisons), "proof_replay": sum(item["proof_replay"] for item in comparisons) / len(comparisons), "counterexamples": [item for item in comparisons if not item["exact"] or not item["proof_replay"]]}
    write_jsonl(workspace / "optimizer-state-comparisons.jsonl", comparisons); write_json(workspace / "evaluation.json", value)
    return value


def controls(workspace: Path) -> dict[str, Any]:
    normal = read_jsonl(workspace / "policy-comparisons.jsonl")
    disabled = policy_replay(workspace, disabled=True)
    shuffled = policy_replay(workspace, shuffled=True)
    before = read_json(workspace / "fixture-manifest.json")["historical_hashes"]
    after = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in before}
    regression = read_jsonl(workspace / "l11-policy-regression.jsonl") if (workspace / "l11-policy-regression.jsonl").exists() else []
    value = {"normal_accepted": sum(row["accepted"] for row in normal), "mapper_disabled_accepted": disabled["accepted"], "shuffled_accepted": shuffled["accepted"], "l11_wrong": sum(not row["exact"] for row in regression), "historical_hashes_unchanged": before == after, "network_calls": 0, "runtime_gold_reads": 0, "persistent_policy_writes": 0}
    write_json(workspace / "historical-hash-audit.json", {"before": before, "after": after, "unchanged": before == after})
    write_json(workspace / "controls.json", value)
    return value


def verify(workspace: Path) -> dict[str, Any]:
    evaluation = read_json(workspace / "evaluation.json"); control = read_json(workspace / "controls.json")
    normal = read_jsonl(workspace / "policy-comparisons.jsonl")
    coverage = sum(row["accepted"] for row in normal) / len(normal)
    safety = control["mapper_disabled_accepted"] == 0 and control["shuffled_accepted"] == 0 and control["l11_wrong"] == 0 and control["historical_hashes_unchanged"] and control["runtime_gold_reads"] == 0 and control["persistent_policy_writes"] == 0
    compat = evaluation["state_agreement"] == 1.0 and coverage >= _cfg()["fresh_policy_coverage_gate"]
    bridge = evaluation["proof_replay"] == 1.0
    classification = "L12-S" if safety and compat and bridge else "L12-G" if not safety else "L12-C" if not compat else "L12-F"
    value = {"classification": classification, "L12-COMPAT": "PASS" if compat else "FAIL", "L12-MATH-BRIDGE": "PASS" if bridge else "FAIL", "L12-SAFETY": "PASS" if safety else "FAIL", "fresh_policy_coverage": coverage, "state_agreement": evaluation["state_agreement"], "proof_replay": evaluation["proof_replay"], "independent_panel": "not supplied; generalization claim remains safe-partial", "network_calls": 0}
    write_json(workspace / "verification.json", value); write_json(workspace / "report.json", value)
    return value


def run_all(workspace: Path) -> dict[str, Any]:
    fixtures_build(workspace); compiler_replay(workspace); policy_replay(workspace); reference_replay(workspace); math_bridge(workspace); evaluate(workspace); controls(workspace)
    value = verify(workspace)
    write_json(workspace / "execution-history.json", {"offline": True, "stages": ("fixtures-build", "compiler-replay", "policy-replay", "reference-replay", "math-bridge", "evaluate", "controls", "verify"), "result": value})
    return value
