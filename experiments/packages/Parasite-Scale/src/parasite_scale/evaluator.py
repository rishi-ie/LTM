"""Independent, minimal scoring over evaluator-only generated expectations."""

from __future__ import annotations

import json
from pathlib import Path


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def score(gold_path: Path, predictions_path: Path) -> dict:
    gold = {row["case_id"]: row for row in read_jsonl(gold_path)}
    predictions = {row["case_id"]: row for row in read_jsonl(predictions_path)}
    if set(gold) != set(predictions):
        return {"verified": False, "failure": "CASE_SET_MISMATCH", "rows": []}
    rows = []
    for case_id, expected in gold.items():
        actual = predictions[case_id]
        exact = actual.get("disposition") == expected["disposition"] and bool(actual.get("verified"))
        # The evaluator has no runtime imports.  It nevertheless checks a
        # necessary composition invariant before accepting a claimed endpoint.
        if expected["disposition"] == "candidate" and int(expected.get("depth", 0)) > 1:
            exact = exact and int(actual.get("certificate_size", 0)) >= int(expected["depth"])
        rows.append({"case_id": case_id, "exact": exact, "expected": expected["disposition"], "actual": actual.get("disposition")})
    return {"verified": all(row["exact"] for row in rows), "agreement": sum(row["exact"] for row in rows) / len(rows), "incorrect_accepted": sum(not row["exact"] and row["actual"] == "candidate" for row in rows), "rows": rows}
