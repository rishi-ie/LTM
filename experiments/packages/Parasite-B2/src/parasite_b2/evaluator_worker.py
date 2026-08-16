from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evaluator import pass_at_two, replay
from .grid import parse_grid
from .prior import manifest


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--public", type=Path, required=True); parser.add_argument("--gold", type=Path, required=True); parser.add_argument("--predictions", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); parser.add_argument("--expanded", action="store_true"); args = parser.parse_args()
    public = {item["task_id"]: item for item in json.loads(args.public.read_text())}; gold = {item["task_id"]: item for item in json.loads(args.gold.read_text())}; predictions = {item["task_id"]: item for item in json.loads(args.predictions.read_text())}
    rows = []
    for task_id, expected in gold.items():
        task, item = public.get(task_id), predictions.get(task_id)
        valid = bool(task and item and item["prior_field_hash"] == manifest(args.expanded)["prior_field_hash"] and item["runtime_gold_reads"] == 0)
        if valid:
            for program in item["programs"]:
                for pair in task["train"]: valid = valid and replay(tuple(program["operations"]), tuple(tuple(value) for value in program["recolor"]), parse_grid(pair["input"])) == parse_grid(pair["output"])
        predicted = item["predictions"] if item else []
        full = [pass_at_two(answer, target) for answer, target in zip(predicted, expected["outputs"])]
        first = [pass_at_two(answer[:1], target) for answer, target in zip(predicted, expected["outputs"])]
        rows.append({"task_id": task_id, "valid": valid, "pass1": bool(first) and all(first), "pass2": bool(full) and all(full), "candidate_count": item["candidates_explored"] if item else 0})
    result = {"tasks": len(rows), "valid": sum(item["valid"] for item in rows), "pass1": sum(item["pass1"] for item in rows), "pass2": sum(item["pass2"] for item in rows), "rows": rows}
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"); return 0 if result["valid"] == result["tasks"] else 1


if __name__ == "__main__": raise SystemExit(main())
