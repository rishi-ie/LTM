from __future__ import annotations

import argparse
import json
from pathlib import Path

from parasite_l9.contracts import Atom, L9Factor, Prompt, SignedLiteral
from parasite_l9.runtime import L9Runtime


def _field(raw: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...]]:
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def _result(result):
    return {"disposition": result.disposition, "selected": None if result.selected_literal is None else {"atom_id": result.selected_literal.atom_id, "polarity": result.selected_literal.polarity}, "candidates": [{"atom_id": item.literal.atom_id, "polarity": item.literal.polarity, "activation": item.activation, "opposing": item.opposing_activation} for item in result.candidates], "states": [{"atom_id": item.atom_id, "positive": item.positive, "negative": item.negative, "tension": item.tension} for item in result.atom_states], "factors": dict(result.factor_activations), "objective": result.objective, "residual": result.residual, "policy_hash": result.policy_hash, "trajectory": [{"sweep": item.sweep, "objective": item.objective, "residual": item.residual, "state_hash": item.state_hash} for item in result.trajectory], "factual_operations": list(result.factual_operations)}


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--workspace", required=True); args = parser.parse_args()
    workspace = Path(args.workspace)
    fields = {key: _field(value) for key, value in json.loads((workspace / "public-fields.json").read_text()).items()}
    rows = [json.loads(line) for line in (workspace / "public-cases.jsonl").read_text().splitlines()]
    runtime = L9Runtime(); predictions = []
    for row in rows:
        if row["kind"] != "equilibrium":
            predictions.append({"case_id": row["case_id"], "disposition": "not_run"}); continue
        atoms, factors = fields[row["reality"]]
        by_expression = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
        assumptions = tuple(SignedLiteral(by_expression[(item["expression"], item.get("sort", "Prop"))], item.get("polarity", 1)) for item in row["assumptions"])
        prompt = Prompt(row["case_id"], row["reality"], row.get("scope", "global"), row.get("valid_at"), assumptions, row["query_expression"])
        try:
            policy, result = runtime.ask(atoms, factors, prompt, row["policy_text"])
            predictions.append({"case_id": row["case_id"], "policy_hash": policy.policy_hash, **_result(result)})
        except ValueError as error:
            predictions.append({"case_id": row["case_id"], "disposition": "quarantine", "failure": str(error)})
    (workspace / "predictions.jsonl").write_text("\n".join(json.dumps(row, sort_keys=True) for row in predictions) + "\n")
    (workspace / "runtime-process.json").write_text(json.dumps({"pid": __import__("os").getpid(), "gold_reads": 0, "optimizer_process": True}, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
