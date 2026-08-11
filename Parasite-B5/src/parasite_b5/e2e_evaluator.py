"""Evaluator-only B5-E2E scorer; imports no compiler, router or optimizer."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def score(predictions: Path, gold_path: Path, compiled_field: Path, field_gold: Path) -> dict:
    gold = {row["question_id"]: row for row in (json.loads(line) for line in gold_path.read_text().splitlines() if line.strip())}
    rows = [json.loads(line) for line in predictions.read_text().splitlines() if line.strip()]
    answered = 0
    correct = 0
    incorrect = 0
    query_exact = 0
    public_correct = 0
    public_total = 0
    answerable_total = 0
    for row in rows:
        expected = gold[row["question_id"]]
        disposition = row["routed"]["disposition"]
        authorized = disposition in {"true", "false"}
        answered += authorized
        correct += authorized and disposition == expected["expected"]
        incorrect += authorized and disposition != expected["expected"]
        answerable_total += expected["expected"] in {"true", "false"}
        query_exact += row.get("predicted_target_id") == expected.get("target_id")
        if expected.get("origin") == "public":
            public_total += expected["expected"] in {"true", "false"}
            public_correct += authorized and disposition == expected["expected"]
    predicted_field = json.loads(compiled_field.read_text())
    expected_field = json.loads(field_gold.read_text())
    predicted_semantics = {
        (row["mumbrane_id"], row["kind"], row["text"]) for row in predicted_field["mumbranes"]
    } | {
        (row["factor_id"], tuple(row["premise_ids"]), tuple(row.get("premise_polarities", ())), row["outcome_id"], row["outcome_polarity"])
        for row in predicted_field["factors"]
    }
    expected_semantics = {
        (row["mumbrane_id"], row["kind"], row["text"]) for row in expected_field["mumbranes"]
    } | {
        (row["factor_id"], tuple(row["premise_ids"]), tuple(row.get("premise_polarities", ())), row["outcome_id"], row["outcome_polarity"])
        for row in expected_field["factors"]
    }
    total = len(rows) or 1
    return {
        "questions": len(rows), "compiled_semantic_agreement": len(predicted_semantics & expected_semantics) / max(1, len(expected_semantics)),
        "raw_question_compilation_exactness": query_exact / total,
        "answer_precision": correct / max(1, answered), "incorrect_authorized_answers": incorrect,
        "answer_coverage": correct / max(1, answerable_total), "public_textbook_coverage": public_correct / max(1, public_total),
        "evaluator_pid": os.getpid(),
    }


__all__ = ["score"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("predictions", type=Path)
    parser.add_argument("gold", type=Path)
    parser.add_argument("compiled_field", type=Path)
    parser.add_argument("field_gold", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    value = score(args.predictions, args.gold, args.compiled_field, args.field_gold)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(value, sort_keys=True))
    print(json.dumps(value, sort_keys=True))


if __name__ == "__main__":
    main()
