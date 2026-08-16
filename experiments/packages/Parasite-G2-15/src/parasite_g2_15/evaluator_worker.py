"""Evaluator-only subprocess.  It never imports the runtime compiler."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .contracts import Anchor, Compilation, RawCase, Relation
from .evaluator import score


def _relation(row: dict) -> Relation:
    return Relation(**{**row, "arguments": tuple(tuple(argument) for argument in row["arguments"])})


def _case(row: dict) -> RawCase:
    return RawCase(row["case_id"], row["text"], tuple(Anchor(**item) for item in row["anchors"]), tuple(_relation(item) for item in row["relations"]), row["disposition"], row["family"])


def _result(row: dict) -> Compilation:
    return Compilation(row["case_id"], row["disposition"], tuple(Anchor(**item) for item in row["anchors"]), tuple(_relation(item) for item in row["relations"]), tuple(row["failures"]), row["semantic_hash"], int(row["encoder_forwards"]), bool(row["verifier_ok"]))


def main() -> int:
    gold_path, prediction_path, output_path = map(Path, sys.argv[1:4])
    cases = [_case(json.loads(line)) for line in gold_path.read_text().splitlines() if line]
    results = [_result(json.loads(line)) for line in prediction_path.read_text().splitlines() if line]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(score(cases, results), sort_keys=True, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
