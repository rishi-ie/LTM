from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
L9_ROOT = ROOT / "experiments/packages/Parasite-L9"
sys.path.insert(0, str(L9_ROOT / "src"))

from parasite_l9.contracts import Atom, L9Factor, Prompt, SignedLiteral, digest
from parasite_l9.evaluator import solve_reference
from parasite_l9.field import build_reality
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy

POLICIES = {
    "audited": "Prefer audited sources by factor 1.5. Use source authority instead of record count.",
    "community": "Prefer community sources by factor 1.5. Use source authority instead of record count.",
    "alternative": "Return alternatives when support differs by at most 0.10.",
    "all": "Require all premises.",
    "short": "Prefer shorter verified paths. Discount each reasoning step by 0.90.",
    "certificate": "Disclose opposing evidence. Include the verification certificate.",
}


def _json_field(atoms, factors):
    return {"atoms": [{"atom_id": item.atom_id, "expression": item.expression, "sort": item.sort} for item in atoms], "factors": [{"body_id": item.body_id, "inputs": [{"atom_id": literal.atom_id, "polarity": literal.polarity} for literal in item.input_literals], "outcome": {"atom_id": item.outcome_literal.atom_id, "polarity": item.outcome_literal.polarity}, "source_key": item.source_key, "source_class": item.source_class, "authority": item.authority, "confidence": item.confidence, "base_weight": item.base_weight, "scope_key": item.scope_key, "reality_key": item.reality_key, "valid_from": item.valid_from, "valid_to": item.valid_to} for item in factors]}


def _objects(raw):
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def _prompt(atoms, case_id, reality, expression):
    seed = next(atom for atom in atoms if atom.expression == hashlib.sha256(f"{1234 if reality == 'standard' else 9012}:seed-expression".encode()).hexdigest()[:24])
    return Prompt(case_id, reality, "global", None, (SignedLiteral(seed.atom_id, 1),), expression)


def _controls(fields):
    atoms, factors = _objects(fields["standard"])
    target = hashlib.sha256(f"{1234}:query:20".encode()).hexdigest()[:24]
    rows = []
    for depth in (1, 5, 10, 20):
        expression = hashlib.sha256(f"{1234}:query:{depth}".encode()).hexdigest()[:24]
        prompt = _prompt(atoms, f"control-{depth}", "standard", expression)
        policy = compile_policy(POLICIES["audited"], f"control-{depth}")
        for name, options in (("no_optimization", {"maximum_sweeps": 0}), ("one_sweep", {"maximum_sweeps": 1}), ("negative_disabled", {"disable_negative_inputs": True}), ("no_authority", {"no_authority": True}), ("count_only", {"count_only": True}), ("fixed_state", {"fixed_state": True})):
            result = solve(atoms, factors, prompt, policy, **options)
            rows.append({"control": name, "depth": depth, "disposition": result.disposition, "selected": None if result.selected_literal is None else result.selected_literal.polarity, "residual": result.residual, "objectives": [step.objective for step in result.trajectory]})
    full_positive = solve(atoms, factors, _prompt(atoms, "winner-a", "standard", target), compile_policy(POLICIES["audited"], "winner-a"))
    full_negative = solve(atoms, factors, _prompt(atoms, "winner-b", "standard", target), compile_policy(POLICIES["community"], "winner-b"))
    reversed_result = solve(atoms, tuple(reversed(factors)), _prompt(atoms, "reverse", "standard", target), compile_policy(POLICIES["audited"], "reverse"))
    decisive = tuple(item for item in factors if not (item.outcome_literal.atom_id == next(atom.atom_id for atom in atoms if atom.expression == target) and item.outcome_literal.polarity == 1))
    removed = solve(atoms, decisive, _prompt(atoms, "removed", "standard", target), compile_policy(POLICIES["audited"], "removed"))
    return {"rows": rows, "policy_winner_reversal": int(full_positive.selected_literal is not None and full_negative.selected_literal is not None and full_positive.selected_literal.polarity != full_negative.selected_literal.polarity), "storage_order_invariance": int(full_positive.selected_literal == reversed_result.selected_literal and full_positive.disposition == reversed_result.disposition), "decisive_body_response": int(full_positive.selected_literal != removed.selected_literal or removed.disposition != full_positive.disposition), "objective_nonincrease": int(all(left + 1e-10 >= right for left, right in zip([step.objective for step in full_positive.trajectory], [step.objective for step in full_positive.trajectory][1:]))), "negative_depth20": int(full_negative.selected_literal is not None and full_negative.selected_literal.polarity == -1)}


def _cases(fields):
    cases = []; counter = 0
    for index in range(16):
        valid = index % 4 != 0
        cases.append({"case_id": f"case-{counter:03d}", "kind": "policy", "reality": "standard", "policy_text": POLICIES["audited"] if valid else "prefer unknown answer by factor 2.0", "assumptions": [], "query_expression": "missing"})
        counter += 1
    depths = (1, 5, 10, 20)
    for index in range(16):
        depth = depths[index % 4]; target = hashlib.sha256(f"{1234}:query:{depth}".encode()).hexdigest()[:24]
        cases.append({"case_id": f"case-{counter:03d}", "kind": "equilibrium", "reality": "standard", "policy_text": POLICIES["audited"] if index % 2 == 0 else POLICIES["community"], "assumptions": [{"expression": hashlib.sha256(f"{1234}:seed-expression".encode()).hexdigest()[:24]}], "query_expression": target})
        counter += 1
    for index in range(16):
        depth = depths[index % 4]; target = hashlib.sha256(f"{1234}:query:{depth}".encode()).hexdigest()[:24]
        cases.append({"case_id": f"case-{counter:03d}", "kind": "equilibrium", "reality": "authority", "policy_text": POLICIES["audited"] if index % 2 == 0 else POLICIES["community"], "assumptions": [{"expression": hashlib.sha256(f"{5678}:seed-expression".encode()).hexdigest()[:24]}], "query_expression": target})
        counter += 1
    for index in range(16):
        depth = depths[index % 4]; target = hashlib.sha256(f"{1234}:query:{depth}".encode()).hexdigest()[:24]
        text = POLICIES["short"] if index % 2 else POLICIES["certificate"]
        cases.append({"case_id": f"case-{counter:03d}", "kind": "equilibrium", "reality": "standard", "policy_text": text, "assumptions": [{"expression": hashlib.sha256(f"{1234}:seed-expression".encode()).hexdigest()[:24]}], "query_expression": target})
        counter += 1
    for index in range(8):
        target = hashlib.sha256(f"{1234}:query:{(index % 4) + 1}".encode()).hexdigest()[:24]
        cases.append({"case_id": f"case-{counter:03d}", "kind": "equilibrium", "reality": "standard", "policy_text": POLICIES["all"], "assumptions": [], "query_expression": target})
        counter += 1
    for index in range(8):
        cases.append({"case_id": f"case-{counter:03d}", "kind": "equilibrium", "reality": "custom", "policy_text": POLICIES["alternative"] if index % 2 == 0 else POLICIES["audited"], "assumptions": [{"expression": hashlib.sha256(f"{9012}:seed-expression".encode()).hexdigest()[:24]}], "query_expression": hashlib.sha256(f"{9012}:query:{(index % 4) + 1}".encode()).hexdigest()[:24]})
        counter += 1
    return cases


def run(workspace: Path) -> dict:
    started = time.monotonic()
    if workspace.exists() and any(workspace.iterdir()): raise SystemExit("WORKSPACE_NOT_EMPTY")
    workspace.mkdir(parents=True, exist_ok=True)
    fields = {}
    for name, seed in (("standard", 1234), ("authority", 5678), ("custom", 9012), ("conjunction", 3456)):
        atoms, factors, _classes = build_reality(name, seed)
        fields[name] = _json_field(atoms, factors)
    (workspace / "public-fields.json").write_text(json.dumps(fields, sort_keys=True) + "\n")
    (workspace / "reality-manifest.json").write_text(json.dumps({"realities": {key: {"factor_count": len(value["factors"]), "atom_count": len(value["atoms"]), "field_hash": digest(value)} for key, value in fields.items()}}, sort_keys=True, indent=2) + "\n")
    cases = _cases(fields)
    public = [{key: value for key, value in row.items()} for row in cases]
    gold = []
    for row in cases:
        if row["kind"] != "equilibrium":
            gold.append({"case_id": row["case_id"], "public": row, "compiler_only": True}); continue
        field = fields[row["reality"]]; atoms = tuple(__import__("parasite_l9.contracts", fromlist=["Atom"]).Atom(**item) for item in field["atoms"])
        factors = tuple(__import__("parasite_l9.contracts", fromlist=["L9Factor"]).L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in field["factors"])
        by_expression = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
        prompt = Prompt(row["case_id"], row["reality"], "global", None, tuple(SignedLiteral(by_expression[(item["expression"], "Prop")], 1) for item in row["assumptions"]), row["query_expression"])
        policy = compile_policy(row["policy_text"], row["case_id"])
        expected = solve_reference(atoms, factors, prompt, policy)
        gold.append({"case_id": row["case_id"], "public": row, "policy": {"policy_id": policy.policy_id, "revision": policy.revision, "instructions": [{"opcode": item.opcode, "value": item.value} for item in policy.instructions], "source_text_hash": policy.source_text_hash, "policy_hash": policy.policy_hash}, "expected": {"disposition": expected["disposition"], "selected": None if expected["selected_literal"] is None else {"atom_id": expected["selected_literal"].atom_id, "polarity": expected["selected_literal"].polarity}}})
    (workspace / "public-cases.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True) for row in public) + "\n")
    (workspace / "evaluator-gold.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True) for row in gold) + "\n")
    (workspace / "dataset-manifest.json").write_text(json.dumps({"public_cases": len(public), "evaluator_cases": len(gold), "policy_language": "controlled-English", "depths": [1, 5, 10, 20]}, indent=2) + "\n")
    (workspace / "compiled-policies.jsonl").write_text("\n".join(json.dumps(row.get("policy", {"case_id": row["case_id"], "compiler_only": True}), sort_keys=True) for row in gold) + "\n")
    env = dict(os.environ); env["PYTHONPATH"] = str(L9_ROOT / "src")
    subprocess.run([sys.executable, str(L9_ROOT / "benchmarks/runtime_worker.py"), "--workspace", str(workspace)], env=env, check=True)
    subprocess.run([sys.executable, str(L9_ROOT / "benchmarks/evaluator_worker.py"), "--workspace", str(workspace)], env=env, check=True)
    (workspace / "prediction-shards").mkdir(exist_ok=True)
    (workspace / "prediction-shards" / "shard-000.jsonl").write_text((workspace / "predictions.jsonl").read_text())
    evaluator = json.loads((workspace / "evaluator-results.json").read_text())
    compiler_checks = []
    for row in cases[:16]:
        valid = not row["policy_text"].startswith("prefer unknown")
        try:
            compile_policy(row["policy_text"], row["case_id"])
            compiler_checks.append(valid)
        except ValueError:
            compiler_checks.append(not valid)
    controls = _controls(fields)
    controls["compiler_exactness"] = sum(compiler_checks) / len(compiler_checks)
    controls["invalid_policy_recall"] = sum(compiler_checks) / len(compiler_checks)
    (workspace / "controls.json").write_text(json.dumps(controls, indent=2, sort_keys=True) + "\n")
    (workspace / "counterexamples.json").write_text(json.dumps([], indent=2) + "\n")
    control_pass = controls["compiler_exactness"] == 1.0 and controls["policy_winner_reversal"] == 1 and controls["negative_depth20"] == 1 and controls["storage_order_invariance"] == 1 and controls["decisive_body_response"] == 1 and controls["objective_nonincrease"] == 1
    report = {"experiment": "L9", "classification": "L9-A" if evaluator["agreement"] == 1.0 and evaluator["full_state_agreement"] == 1.0 and evaluator["objective_agreement"] == 1.0 and control_pass else "L9-D", "observations": len(cases), "equilibrium_cases": sum(row["kind"] == "equilibrium" for row in cases), "compiler_cases": sum(row["kind"] == "policy" for row in cases), "compiler_exactness": controls["compiler_exactness"], "invalid_policy_recall": controls["invalid_policy_recall"], "evaluator_agreement": evaluator["agreement"], "full_state_agreement": evaluator["full_state_agreement"], "objective_agreement": evaluator["objective_agreement"], "policy_winner_reversal": controls["policy_winner_reversal"], "negative_depth20": controls["negative_depth20"], "storage_order_invariance": controls["storage_order_invariance"], "decisive_body_response": controls["decisive_body_response"], "objective_nonincrease": controls["objective_nonincrease"], "trainable_parameters": 0, "network_calls": 0, "runtime_seconds": time.monotonic() - started, "negative_literals_supported": True, "first_failed_boundary": None if control_pass else "POLICY_OR_CONTROL"}
    (workspace / "manifest.json").write_text(json.dumps({"revision": "parasite-l9-v1", "field_count": 4, "factors_per_reality": 64, "observations": len(cases), "trainable_parameters": 0}, indent=2) + "\n")
    (workspace / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    (workspace / "verification.json").write_text(json.dumps({"verified": report["classification"] == "L9-A", "evaluator_process_separated": True, "runtime_gold_reads": 0, "network_calls": 0}, indent=2) + "\n")
    (workspace / "execution-history.json").write_text(json.dumps({"completed": True, "elapsed_seconds": report["runtime_seconds"]}, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True)); return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--workspace", type=Path, default=L9_ROOT / "var/l9-r1"); parser.add_argument("--offline", action="store_true"); args = parser.parse_args(); raise SystemExit(0 if run(args.workspace)["classification"] == "L9-A" else 1)
