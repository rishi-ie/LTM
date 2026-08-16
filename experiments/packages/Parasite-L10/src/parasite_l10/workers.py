from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .corpus import from_row
from .evaluator import verify
from .field import build_knowledge
from .policy import compile_policy, policy_text
from .runtime import solve_question


def _result_row(result) -> dict:
    return {
        "question_id": result.question_id,
        "disposition": result.disposition,
        "selected_choice": result.selected_choice,
        "alternatives": result.alternatives,
        "atom_states": result.atom_states,
        "factor_activations": result.factor_activations,
        "trajectory": [
            {
                "sweep": item.sweep,
                "objective": item.objective,
                "residual": item.residual,
                "state_hash": item.state_hash,
            }
            for item in result.trajectory
        ],
        "certificate": None
        if result.certificate is None
        else {
            "supporting_factor_ids": result.certificate.supporting_factor_ids,
            "policy_hash": result.certificate.policy_hash,
            "certificate_hash": result.certificate.certificate_hash,
        },
        "objective": result.objective,
        "residual": result.residual,
        "factual_operations": [],
    }


def runtime(workspace: Path, track: str) -> None:
    bodies, manifest = build_knowledge()
    rows = [
        from_row(json.loads(line))
        for line in (workspace / "locked" / "public-cases.jsonl").read_text().splitlines()
    ]
    predictions = []
    for question in rows:
        policy = None
        if track in {"D", "C"}:
            policy = compile_policy(policy_text(question.family), question.family, manifest)
        elif track == "E":
            wrong = {"boolean": "shuffle", "shuffle": "logic", "logic": "boolean"}[question.family]
            policy = compile_policy(policy_text(wrong), wrong, manifest)
        use_bodies = bodies if track in {"B", "D", "E"} else ()
        try:
            predictions.append(_result_row(solve_question(question, use_bodies, policy)))
        except ValueError as error:
            predictions.append(
                {
                    "question_id": question.question_id,
                    "disposition": "unknown",
                    "selected_choice": None,
                    "failure_codes": [str(error)],
                    "factual_operations": [],
                }
            )
    path = workspace / "prediction-shards"
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{track}.jsonl").write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in predictions) + "\n"
    )
    (workspace / f"runtime-{track}.json").write_text(
        json.dumps({"pid": os.getpid(), "gold_reads": 0, "track": track}, sort_keys=True) + "\n"
    )


def evaluator(workspace: Path, track: str) -> None:
    gold = {
        row["question_id"]: row
        for row in (
            json.loads(line)
            for line in (workspace / "locked" / "evaluator-gold.jsonl").read_text().splitlines()
        )
    }
    predictions = {
        row["question_id"]: row
        for row in (
            json.loads(line)
            for line in (workspace / "prediction-shards" / f"{track}.jsonl")
            .read_text()
            .splitlines()
        )
    }
    rows = []
    for case_id, row in gold.items():
        prediction = predictions[case_id]
        check = verify(from_row(row["public"]), prediction, row["expected"])
        rows.append(
            {
                "question_id": case_id,
                "family": row["public"]["family"],
                "depth": row["depth"],
                **check,
            }
        )
    correct = sum(item["correct"] for item in rows)
    accepted_wrong = sum(item["accepted"] and not item["correct"] for item in rows)
    report = {
        "track": track,
        "pid": os.getpid(),
        "cases": len(rows),
        "accuracy": correct / len(rows),
        "accepted_precision": (
            sum(item["accepted"] and item["correct"] for item in rows)
            / sum(item["accepted"] for item in rows)
        )
        if any(item["accepted"] for item in rows)
        else 1.0,
        "incorrect_accepted": accepted_wrong,
        "verification": sum(item["verified"] for item in rows) / len(rows),
        "rows": rows,
    }
    (workspace / f"evaluator-{track}.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("runtime", "evaluator"))
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--track", required=True)
    args = parser.parse_args()
    (runtime if args.role == "runtime" else evaluator)(args.workspace, args.track)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
