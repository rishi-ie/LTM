"""Runtime capability worker: public tasks only, no evaluator targets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .runtime import predict, solve_task


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--public", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); parser.add_argument("--no-prior", action="store_true"); parser.add_argument("--deny-gold", type=Path)
    args = parser.parse_args(); denied = 0
    if args.deny_gold:
        target = str(args.deny_gold.resolve())
        def audit(event, values):
            nonlocal denied
            if event == "open" and values and target in str(values[0]): denied += 1; raise PermissionError("EVALUATOR_GOLD_DENIED")
        sys.addaudithook(audit)
    rows = json.loads(args.public.read_text(encoding="utf-8")); output = []
    for task in rows:
        result = solve_task(task, use_prior=not args.no_prior)
        output.append({"task_id": task["task_id"], "disposition": result.disposition, "programs": [{"operations": item.operations, "recolor": item.recolor} for item in result.programs], "predictions": predict(result, [row["input"] for row in task["test"]]), "prior_field_hash": result.prior_field_hash, "state_hash": result.task_state_hash, "candidates_explored": result.candidates_explored, "runtime_gold_reads": denied})
    args.output.write_text(json.dumps(output, separators=(",", ":")), encoding="utf-8"); return 0


if __name__ == "__main__": raise SystemExit(main())
