"""Evaluator-only scorer; it imports neither the B5 runtime solver nor router."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def score(predictions: Path, gold_path: Path, field_path: Path) -> dict:
    gold = {row["question_id"]: row for row in (json.loads(line) for line in gold_path.read_text().splitlines() if line.strip())}
    field = json.loads(field_path.read_text())
    factor_by_id = {row["factor_id"]: row for row in field["factors"]}
    rows = [json.loads(line) for line in predictions.read_text().splitlines() if line.strip()]
    correct = 0
    incorrect_authorized = 0
    answered = 0
    agreement = 0
    depth_correct = 0
    depth_total = 0
    answerable_total = 0
    answerable_correct = 0
    contradiction_total = 0
    contradiction_correct = 0
    state_agreement = 0
    certificate_valid = 0
    frontier_valid = 0
    for row in rows:
        expected = gold[row["question_id"]]["expected"]
        routed = row["routed"]["disposition"]
        full = row["full"]["disposition"]
        agreement += routed == full
        if routed in {"true", "false"}:
            answered += 1
            incorrect_authorized += routed != expected
        correct += routed == expected
        if expected in {"true", "false"}:
            answerable_total += 1
            answerable_correct += routed == expected
        if expected == "inconsistent":
            contradiction_total += 1
            contradiction_correct += routed == expected
        if int(gold[row["question_id"]]["expected_depth"]) >= 11:
            depth_total += 1
            depth_correct += routed == expected
        routed_state = row["routed"]
        frontier = row["frontier"]
        expected_frontier_hash = _digest([
            field["field_hash"], row["question_id"], frontier["mumbrane_ids"],
            frontier["factor_ids"], frontier["complete"],
        ])
        frontier_valid += expected_frontier_hash == frontier["certificate_hash"] == routed_state["frontier_hash"]
        positive = set(field["positive_clamps"]) & set(frontier["mumbrane_ids"])
        negative = set(field.get("negative_clamps", [])) & set(frontier["mumbrane_ids"])
        used: set[str] = set()
        for _ in range(64):
            prior_positive = set(positive)
            prior_negative = set(negative)
            for factor_id in frontier["factor_ids"]:
                factor = factor_by_id[factor_id]
                polarities = factor.get("premise_polarities") or [1] * len(factor["premise_ids"])
                satisfied = all(
                    premise in (prior_positive if polarity > 0 else prior_negative)
                    for premise, polarity in zip(factor["premise_ids"], polarities)
                )
                if satisfied:
                    (positive if factor["outcome_polarity"] > 0 else negative).add(factor["outcome_id"])
                    used.add(factor_id)
            if positive == prior_positive and negative == prior_negative:
                break
        state_agreement += (
            sorted(positive) == routed_state["positive_ids"]
            and sorted(negative) == routed_state["negative_ids"]
            and sorted(used) == routed_state["factor_ids"]
        )
        expected_certificate = _digest([
            field["field_hash"], row["question_id"], sorted(positive), sorted(negative),
            sorted(used), frontier["certificate_hash"],
        ])
        certificate_valid += expected_certificate == routed_state["certificate_hash"]
    total = len(rows) or 1
    return {
        "questions": len(rows), "accuracy": correct / total,
        "answer_coverage": answerable_correct / max(1, answerable_total),
        "accepted_precision": (answered - incorrect_authorized) / max(1, answered),
        "incorrect_authorized_answers": incorrect_authorized,
        "full_minimap_agreement": agreement / total,
        "depth_11_20_accuracy": depth_correct / max(1, depth_total),
        "contradiction_accuracy": contradiction_correct / max(1, contradiction_total),
        "full_state_agreement": state_agreement / total,
        "coverage_certificate_validity": frontier_valid / total,
        "proof_certificate_validity": certificate_valid / total,
        "evaluator_pid": os.getpid(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("predictions", type=Path)
    parser.add_argument("gold", type=Path)
    parser.add_argument("field", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    value = score(args.predictions, args.gold, args.field)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(value, sort_keys=True))
    print(json.dumps(value, sort_keys=True))


if __name__ == "__main__":
    main()
