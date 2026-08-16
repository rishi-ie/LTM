from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evaluator import pass_at_two, replay
from .grid import parse_grid
from .prior import manifest


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--public", type=Path, required=True); parser.add_argument("--gold", type=Path, required=True); parser.add_argument("--predictions", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    public = {row["task_id"]: row for row in json.loads(args.public.read_text())}; gold = {row["task_id"]: row for row in json.loads(args.gold.read_text())}; predictions = {row["task_id"]: row for row in json.loads(args.predictions.read_text())}
    rows = []
    for task_id, expected in gold.items():
        item, task = predictions.get(task_id), public.get(task_id)
        if item is None or task is None: rows.append({"task_id": task_id, "valid": False, "pass1": False, "pass2": False, "reason": "CASE_MISSING"}); continue
        verified = item["prior_field_hash"] == manifest()["prior_field_hash"] and item["runtime_gold_reads"] == 0
        for program in item["programs"]:
            for pair in task["train"]:
                verified = verified and replay(tuple(program["operations"]), tuple(tuple(x) for x in program["recolor"]), parse_grid(pair["input"])) == parse_grid(pair["output"])
        answers = item["predictions"]; exact = [pass_at_two(answer, target) for answer, target in zip(answers, expected["outputs"])]
        first = [pass_at_two(answer[:1], target) for answer, target in zip(answers, expected["outputs"])]
        rows.append({"task_id": task_id, "valid": verified, "pass1": all(first), "pass2": all(exact), "candidate_count": item["candidates_explored"]})
    result = {"tasks": len(rows), "valid": sum(row["valid"] for row in rows), "pass1": sum(row["pass1"] for row in rows), "pass2": sum(row["pass2"] for row in rows), "rows": rows}
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"); return 0 if result["valid"] == result["tasks"] else 1


if __name__ == "__main__": raise SystemExit(main())
