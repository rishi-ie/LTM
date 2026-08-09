from __future__ import annotations

import argparse
import json
from pathlib import Path

from parasite_l9.contracts import (
    Atom,
    AtomState,
    CandidateState,
    CompiledReasoningPolicy,
    EquilibriumStep,
    L9Factor,
    L9Result,
    PolicyInstruction,
    Prompt,
    SignedLiteral,
)
from parasite_l9.evaluator import verify_result


def _field(raw: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...]]:
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def _result(raw: dict, policy_hash: str) -> L9Result:
    selected = None if raw["selected"] is None else SignedLiteral(**raw["selected"])
    candidates = tuple(CandidateState(SignedLiteral(item["atom_id"], item["polarity"]), item["activation"], item["opposing"], abs(item["activation"] - item["opposing"]), (), ()) for item in raw.get("candidates", ()))
    states = tuple(AtomState(item["atom_id"], item["positive"], item["negative"], item["tension"]) for item in raw.get("states", ()))
    trace = tuple(EquilibriumStep(item["sweep"], item["objective"], item["residual"], item["state_hash"]) for item in raw.get("trajectory", ()))
    return L9Result(raw["disposition"], selected, candidates, states, tuple(sorted(raw.get("factors", {}).items())), (), (), trace, raw.get("objective", 0.0), raw.get("residual", 0.0), policy_hash, ())


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--workspace", required=True); args = parser.parse_args()
    workspace = Path(args.workspace)
    fields = {key: _field(value) for key, value in json.loads((workspace / "public-fields.json").read_text()).items()}
    gold = {row["case_id"]: row for row in (json.loads(line) for line in (workspace / "evaluator-gold.jsonl").read_text().splitlines())}
    predictions = {row["case_id"]: row for row in (json.loads(line) for line in (workspace / "predictions.jsonl").read_text().splitlines())}
    verified = 0; state_matches = 0; objective_matches = 0; rows = []
    for case_id, expected in gold.items():
        row = expected["public"]
        if row["kind"] != "equilibrium":
            continue
        atoms, factors = fields[row["reality"]]
        by_expression = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
        prompt = Prompt(case_id, row["reality"], row.get("scope", "global"), row.get("valid_at"), tuple(SignedLiteral(by_expression[(item["expression"], item.get("sort", "Prop"))], item.get("polarity", 1)) for item in row["assumptions"]), row["query_expression"])
        policy_raw = expected["policy"]
        policy = CompiledReasoningPolicy(policy_raw["policy_id"], policy_raw["revision"], tuple(PolicyInstruction(item["opcode"], item["value"]) for item in policy_raw["instructions"]), policy_raw["source_text_hash"], policy_raw["policy_hash"])
        prediction = predictions[case_id]
        result = _result(prediction, policy.policy_hash)
        check = verify_result(result, atoms, factors, prompt, policy)
        if check["expected_selected"] is not None:
            literal = check["expected_selected"]
            check["expected_selected"] = {"atom_id": literal.atom_id, "polarity": literal.polarity}
        verified += int(bool(check["verified"])); state_matches += int(bool(check["state_match"] and check["factor_match"])); objective_matches += int(bool(check["objective_match"]))
        rows.append({"case_id": case_id, **check})
    report = {"evaluator_pid": __import__("os").getpid(), "cases": len(rows), "agreement": verified / len(rows) if rows else 0.0, "full_state_agreement": state_matches / len(rows) if rows else 0.0, "objective_agreement": objective_matches / len(rows) if rows else 0.0, "runtime_optimizer_imported": "parasite_l9.optimizer" in __import__("sys").modules, "rows": rows}
    (workspace / "evaluator-results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return 0 if report["agreement"] == 1.0 and report["full_state_agreement"] == 1.0 and report["objective_agreement"] == 1.0 and not report["runtime_optimizer_imported"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
