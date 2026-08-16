"""Separate runtime and evaluator process entry points for B4-R2."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .contracts import hash_json
from .runtime import compile_folio_query, compile_folio_world, solve


def _rows(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def runtime(public: Path, output: Path) -> int:
    predictions = []
    for row in _rows(public):
        try:
            reality = compile_folio_world(row["story_id"], row["premises_fol"], hash_json(row["premises_fol"]))
            query = compile_folio_query(row["example_id"], reality, row["conclusion_fol"])
            result = solve(reality, query)
            predictions.append({"example_id": row["example_id"], "status": "ok", "prediction": result.as_dict(), "reality_hash": reality.generation_hash})
        except (KeyError, ValueError) as error:
            predictions.append({"example_id": row["example_id"], "status": "unsupported_logic", "error": str(error)})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in predictions))
    return 0


def evaluate(public: Path, gold: Path, predictions: Path, output: Path) -> int:
    # Independent scoring: this deliberately imports neither runtime nor compiler.
    gold_labels = {row["example_id"]: row["label"] for row in _rows(gold)}
    predicted = {row["example_id"]: row for row in _rows(predictions)}
    label_map = {"true": "True", "false": "False", "unknown": "Uncertain", "inconsistent": "Inconsistent"}
    total = len(gold_labels); answered = 0; correct = 0; wrong_authorized = 0
    by_label = {label: [0, 0] for label in ("True", "False", "Uncertain")}
    for key, expected in gold_labels.items():
        result = predicted.get(key, {})
        actual = label_map.get(result.get("prediction", {}).get("disposition"))
        if actual is not None:
            answered += 1
            if actual == expected:
                correct += 1; by_label[expected][0] += 1
            else:
                wrong_authorized += 1
        by_label[expected][1] += 1
    output.write_text(json.dumps({"status": "scored", "official_full_accuracy": correct / total, "eligible_accuracy": correct / total, "answered": answered, "incorrect_authorized": wrong_authorized, "per_label_accuracy": {key: value[0] / value[1] for key, value in by_label.items()}, "verdict": "pending-gates"}, indent=2, sort_keys=True) + "\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("runtime", "evaluate")); parser.add_argument("--public", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); parser.add_argument("--gold", type=Path); parser.add_argument("--predictions", type=Path)
    args = parser.parse_args()
    return runtime(args.public, args.output) if args.mode == "runtime" else evaluate(args.public, args.gold, args.predictions, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
