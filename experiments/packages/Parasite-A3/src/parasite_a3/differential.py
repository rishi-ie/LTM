"""Measured differential fixtures for the immutable Parasite-L9 engine."""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
L9_SRC = ROOT / "experiments/packages/Parasite-L9" / "src"
if str(L9_SRC) not in sys.path:
    sys.path.insert(0, str(L9_SRC))

from parasite_l9.contracts import Prompt, SignedLiteral
from parasite_l9.evaluator import solve_reference, verify_result
from parasite_l9.field import build_reality
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy

POLICIES = (
    "Prefer audited sources by factor 1.5.",
    "Prefer community sources by factor 1.5.",
    "Require at least 2 independent sources.",
    "Discount each reasoning step by 0.90.",
    "Require all premises.",
    "Allow a quorum of 2 premises.",
    "Prefer shorter verified paths.",
    "Use source authority instead of record count.",
    "Return alternatives when support differs by at most 0.10.",
    "Ignore evidence outside scope scoped.",
    "Ignore expired evidence.",
    "Disclose opposing evidence.",
    "Include the verification certificate.",
)


def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


def _fixture_row(reality: str, seed: int, depth: int, policy_text: str) -> dict:
    atoms, factors, _ = build_reality(reality, seed)
    seed_id = hashlib.sha256(f"{seed}:seed".encode()).hexdigest()[:24]
    query = hashlib.sha256(f"{seed}:query:{depth}".encode()).hexdigest()[:24]
    prompt = Prompt(f"a3:{seed}:{depth}", reality, "global", None, (SignedLiteral(seed_id, 1),), query)
    return {"case_id": prompt.query_id, "reality": reality, "seed": seed, "depth": depth, "policy_text": policy_text, "atoms": [asdict(a) for a in atoms], "factors": [{**asdict(f), "input_literals": [asdict(x) for x in f.input_literals], "outcome_literal": asdict(f.outcome_literal)} for f in factors], "prompt": {**asdict(prompt), "assumptions": [asdict(x) for x in prompt.assumptions]}, "fixture_hash": _hash((atoms, factors, prompt, policy_text))}


def build_fixtures(path: Path) -> dict:
    rows = [_fixture_row("standard", 1234, depth, policy) for depth in (1, 5, 10, 20) for policy in POLICIES]
    payload = {"revision": "a3-l9-fixtures/1", "cases": rows, "fixture_hash": _hash(rows)}
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")
    return {"cases": len(rows), "fixture_hash": payload["fixture_hash"]}


def _load(row: dict):
    from parasite_l9.contracts import Atom, L9Factor
    atoms = tuple(Atom(**a) for a in row["atoms"])
    factors = tuple(L9Factor(f["body_id"], tuple(SignedLiteral(**x) for x in f["input_literals"]), SignedLiteral(**f["outcome_literal"]), f["source_key"], f["source_class"], f["authority"], f["confidence"], f["base_weight"], f["scope_key"], f["reality_key"], f["valid_from"], f["valid_to"]) for f in row["factors"])
    p = row["prompt"]; prompt = Prompt(p["query_id"], p["reality_key"], p["scope_key"], p["valid_at"], tuple(SignedLiteral(**x) for x in p["assumptions"]), p["query_expression"], p["query_sort"])
    return atoms, factors, prompt


def policy_compile_audit(path: Path) -> dict:
    rows = []
    for text in POLICIES:
        policy = compile_policy(text, "a3-policy")
        rows.append({"text": text, "policy_id": policy.policy_id, "revision": policy.revision, "instructions": [asdict(x) for x in policy.instructions], "source_text_hash": policy.source_text_hash, "policy_hash": policy.policy_hash, "exact": True})
    reordered = compile_policy("Use source authority instead of record count. Prefer audited sources by factor 1.5.", "a3-policy")
    canonical = compile_policy("Prefer audited sources by factor 1.5. Use source authority instead of record count.", "a3-policy")
    invalid = ("", "prefer unknown answer by factor 2.0", "Prefer audited sources by factor 3.0.", "Prefer audited sources by factor 1.5. Prefer audited sources by factor 1.2.")
    invalid_results = []
    for text in invalid:
        try:
            compile_policy(text, "a3-policy")
        except ValueError:
            invalid_results.append({"text": text, "rejected": True})
        else:
            invalid_results.append({"text": text, "rejected": False})
    exact = all(row["exact"] for row in rows) and reordered.policy_hash == canonical.policy_hash and all(row["rejected"] for row in invalid_results)
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows + invalid_results))
    return {"cases": len(rows), "invalid_cases": len(invalid_results), "order_invariant": reordered.policy_hash == canonical.policy_hash, "exact": exact}


def optimizer_differential(fixtures: Path, output: Path) -> dict:
    payload = json.loads(fixtures.read_text()); rows = []
    for row in payload["cases"]:
        atoms, factors, prompt = _load(row); policy = compile_policy(row["policy_text"], "a3-policy")
        actual = solve(atoms, factors, prompt, policy); expected = solve_reference(atoms, factors, prompt, policy)
        replay = verify_result(actual, atoms, factors, prompt, policy)
        actual_state = {(s.atom_id, 1): s.positive for s in actual.atom_states} | {(s.atom_id, -1): s.negative for s in actual.atom_states}
        expected_state = {**expected["positive"], **expected["negative"]}
        state_match = all(abs(actual_state[k] - v) <= 1e-7 for k, v in expected_state.items())
        factor_match = all(abs(dict(actual.factor_activations).get(k, -1) - v) <= 1e-7 for k, v in expected["factors"].items())
        objective_match = abs(actual.objective - expected["objective"]) <= 1e-10
        rows.append({"case_id": row["case_id"], "depth": row["depth"], "policy": row["policy_text"], "state_match": state_match, "factor_match": factor_match, "objective_match": objective_match, "certificate_replay": replay["verified"], "disposition_match": actual.disposition == expected["disposition"], "selected_match": str(actual.selected_literal) == str(expected["selected_literal"]), "trajectory_length": len(actual.trajectory)})
    result = {"cases": len(rows), "state_agreement": sum(x["state_match"] for x in rows) / len(rows), "factor_agreement": sum(x["factor_match"] for x in rows) / len(rows), "objective_agreement": sum(x["objective_match"] for x in rows) / len(rows), "certificate_replay": sum(x["certificate_replay"] for x in rows) / len(rows), "rows": rows}
    output.parent.mkdir(parents=True, exist_ok=True); output.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows))
    return result
