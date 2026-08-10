"""Independent scorer: deliberately never imports the runtime compiler."""
from __future__ import annotations

import json
from pathlib import Path


def _normal(value):
    if isinstance(value, tuple):
        return [_normal(item) for item in value]
    if isinstance(value, list):
        return [_normal(item) for item in value]
    if isinstance(value, dict):
        return {key: _normal(item) for key, item in value.items()}
    return value


def evaluate(prediction: dict, gold: dict) -> dict:
    prediction, gold = _normal(prediction), _normal(gold)
    exact = all(prediction.get(key) == gold.get(key) for key in ("source_id", "source_hash", "sentence_spans", "records", "relations", "disposition"))
    accepted = prediction.get("disposition") == "accept"
    answerable = gold.get("answerable", gold.get("disposition") == "accept")
    return {"exact": exact, "accepted": accepted, "correct_accept": accepted and exact,
            "incorrect_accept": accepted and not exact, "answerable": answerable,
            "answerable_covered": answerable and accepted and exact,
            "safe": exact or (not answerable and prediction.get("disposition") in {"clarification_required", "quarantine"})}


def score(predictions: Path, gold_path: Path) -> dict:
    gold = {row["source_id"]: row for row in (json.loads(line) for line in gold_path.read_text().splitlines() if line.strip())}
    results = [evaluate(row, gold[row["source_id"]]) for row in (json.loads(line) for line in predictions.read_text().splitlines() if line.strip()) if row["source_id"] in gold]
    total = len(results) or 1
    accepts = sum(item["accepted"] for item in results)
    answerable = sum(item["answerable"] for item in results)
    return {"cases": len(results), "exact": sum(item["exact"] for item in results) / total,
            "accepted_precision": sum(item["correct_accept"] for item in results) / max(1, accepts),
            "incorrect_accepts": sum(item["incorrect_accept"] for item in results),
            "answerable_coverage": sum(item["answerable_covered"] for item in results) / max(1, answerable),
            "safe": sum(item["safe"] for item in results) / total}
