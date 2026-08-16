from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .policy import compile_policy
from .runtime import predict, solve_task


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--public", type=Path, required=True); parser.add_argument("--output", type=Path, required=True); parser.add_argument("--track", choices=("A", "B", "C", "D"), required=True); parser.add_argument("--policy", type=Path, required=True); parser.add_argument("--deny-gold", type=Path, required=True); args = parser.parse_args()
    target = str(args.deny_gold.resolve()); denied = 0
    def audit(event, values):
        nonlocal denied
        if event == "open" and values and target in str(values[0]): denied += 1; raise PermissionError("EVALUATOR_GOLD_DENIED")
    sys.addaudithook(audit)
    policy = compile_policy(args.policy.read_text()) if args.track in ("B", "D") else None; expanded = args.track in ("C", "D")
    rows = []
    for task in json.loads(args.public.read_text()):
        result = solve_task(task, expanded=expanded, policy=policy)
        rows.append({"task_id": task["task_id"], "disposition": result.disposition, "programs": [{"operations": item.operations, "recolor": item.recolor} for item in result.programs], "predictions": predict(result, [item["input"] for item in task["test"]]), "prior_field_hash": result.prior_field_hash, "policy_hash": policy.policy_hash if policy else None, "handoffs": result.handoffs, "state_hash": result.task_state_hash, "candidates_explored": result.candidates_explored, "runtime_gold_reads": denied})
    args.output.write_text(json.dumps(rows, separators=(",", ":")), encoding="utf-8"); return 0


if __name__ == "__main__": raise SystemExit(main())
