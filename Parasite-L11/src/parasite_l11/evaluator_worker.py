from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from parasite_l9.contracts import (
    Atom,
    AtomState,
    CandidateState,
    EquilibriumStep,
    L9Factor,
    L9Result,
    Prompt,
    SignedLiteral,
)
from parasite_l9.evaluator import verify_result
from parasite_l9.policy import compile_policy


def _rows(path: Path) -> dict[str, dict]:
    return {row["case_id"]: row for row in (json.loads(line) for line in path.read_text().splitlines() if line)}


def _delta(result: dict, baseline: dict) -> dict:
    return {key: result.get(key) != baseline.get(key) for key in ("disposition", "selected", "states", "factors", "objective", "trajectory", "support", "opposition")}


def _field(raw: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...]]:
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def _prompt(row: dict, atoms: tuple[Atom, ...]) -> Prompt:
    lookup = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
    assumptions = tuple(SignedLiteral(lookup[(item["expression"], item.get("sort", "Prop"))], item.get("polarity", 1)) for item in row["assumptions"])
    return Prompt(row["case_id"], row["reality"], "global", None, assumptions, row["query_expression"])


def _result(raw: dict) -> L9Result:
    selected = None if raw["selected"] is None else SignedLiteral(**raw["selected"])
    candidates = tuple(CandidateState(SignedLiteral(**item["literal"]), item["activation"], item["opposing_activation"], item["margin"], tuple(item["supporting_body_ids"]), tuple(item["opposing_body_ids"])) for item in raw["candidates"])
    states = tuple(AtomState(**item) for item in raw["states"])
    trace = tuple(EquilibriumStep(**item) for item in raw["trajectory"])
    return L9Result(raw["disposition"], selected, candidates, states, tuple(sorted(raw["factors"].items())), tuple(raw["support"]), tuple(raw["opposition"]), trace, raw["objective"], raw["residual"], raw["policy_hash"])


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--input", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    runtime = _rows(args.input / "runtime-predictions.jsonl"); reference = _rows(args.input / "reference-predictions.jsonl"); compiler = _rows(args.input / "compiler-comparisons.jsonl"); panel = _rows(args.input / "locked-panel.jsonl"); fields = json.loads((args.input / "public-fields.json").read_text())
    valid = [row for row in compiler.values() if row["kind"] == "valid"]
    invalid = [row for row in compiler.values() if row["kind"] == "invalid"]
    accepted = [row for row in valid if row["accepted"]]
    state = []; deltas = []
    for row in accepted:
        case_id = row["case_id"]; observed = runtime[case_id]["fresh"]; expected = reference[case_id]["reference"]
        row_data = panel[case_id]; atoms, factors = _field(fields[row_data["reality"]]); policy = compile_policy(row_data["canonical_policy"], "l11-fresh")
        independent = verify_result(_result(observed), atoms, factors, _prompt(row_data, atoms), policy)["verified"]
        exact = observed == expected and independent
        state.append(exact)
        deltas.append(_delta(observed, runtime[case_id]["baseline"]) == _delta(expected, reference[case_id]["baseline"]))
    result = {"valid_cases": len(valid), "invalid_cases": len(invalid), "accepted_valid": len(accepted), "valid_coverage": len(accepted) / len(valid) if valid else 0.0, "wrong_accepted": sum(not row["exact"] for row in accepted), "invalid_rejection": sum(not row["accepted"] for row in invalid) / len(invalid) if invalid else 0.0, "state_agreement": sum(state) / len(state) if state else 1.0, "causal_delta_agreement": sum(deltas) / len(deltas) if deltas else 1.0, "evaluator_optimizer_imported": "parasite_l9.optimizer" in sys.modules}
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return 0


if __name__ == "__main__": raise SystemExit(main())
