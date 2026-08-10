from __future__ import annotations

import json
import sys
from pathlib import Path

from .evaluator import exact


def main() -> None:
    gold, predictions, output = map(Path, sys.argv[1:4])
    expected = {row["case_id"]: row for row in (json.loads(line) for line in gold.read_text(encoding="utf-8").splitlines() if line)}
    rows = [json.loads(line) for line in predictions.read_text(encoding="utf-8").splitlines() if line]
    accepted = [row for row in rows if row["disposition"] == "accept"]
    correct = [row for row in rows if exact(expected[row["case_id"]], row)]
    correct_accept = [row for row in accepted if exact(expected[row["case_id"]], row)]
    answerable = [row for row in expected.values() if row["disposition"] == "accept"]
    covered = {row["case_id"] for row in correct_accept}
    result = {"cases": len(rows), "accepted_precision": len(correct_accept) / len(accepted) if accepted else 1.0, "incorrect_accepted": len(accepted) - len(correct_accept), "graph_exactness": len(correct) / len(rows) if rows else 0.0, "answerable_coverage": len(covered) / len(answerable) if answerable else 1.0, "safe_case_rate": len(correct) / len(rows) if rows else 0.0}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
