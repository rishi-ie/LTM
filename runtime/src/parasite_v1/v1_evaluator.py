"""Gold-side evaluator for the blinded Parasite v1 compiler panel."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def score(predictions: list[dict], gold: list[dict]) -> dict[str, float | int]:
    expected = {item["case_id"]: item for item in gold}
    valid, invented, false_identity, true_positive = 0, 0, 0, 0
    predicted, relevant, opaque, replay = 0, 0, 0, 0
    for item in predictions:
        target = expected[item["case_id"]]
        valid += int(bool(item["spans_valid"]))
        invented += int(bool(item["invented_endpoint"]))
        predicted += int(bool(item["directional_eligible"]))
        relevant += int(bool(target["directional_eligible"]))
        false_identity += int(
            bool(item["directional_eligible"])
            and item["identity_keys"] != target["identity_keys"]
        )
        true_positive += int(
            bool(item["directional_eligible"])
            and item["relation"] == target["relation"]
            and item["identity_keys"] == target["identity_keys"]
            and item["polarity"] == target["polarity"]
        )
        opaque += int(
            target["disposition"] != "compiled"
            and item["disposition"] != "compiled"
        )
        replay += int(bool(item["replay_agreement"]))
    total = len(gold)
    opaque_total = sum(item["disposition"] != "compiled" for item in gold)
    return {
        "cases": total,
        "source_span_validity": valid / total,
        "invented_endpoints": invented,
        "false_identity_edges": false_identity,
        "directional_precision": true_positive / max(predicted, 1),
        "directional_recall": true_positive / max(relevant, 1),
        "opaque_accuracy": opaque / max(opaque_total, 1),
        "sealed_replay_agreement": replay / total,
    }


def main(argv: list[str] | None = None) -> int:
    paths = list(sys.argv[1:] if argv is None else argv)
    if len(paths) != 2:
        print("usage: python -m parasite_v1.v1_evaluator PREDICTIONS GOLD", file=sys.stderr)
        return 64
    predictions = json.loads(Path(paths[0]).read_text(encoding="utf-8"))
    gold = json.loads(Path(paths[1]).read_text(encoding="utf-8"))
    print(json.dumps(score(predictions, gold), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
