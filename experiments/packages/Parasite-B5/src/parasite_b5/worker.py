from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .contracts import BookFactor, BookField, BookMumbrane, BookQuestion
from .core import route, solve


def load_field(path: Path) -> BookField:
    data = json.loads(path.read_text())
    mumbranes = tuple(BookMumbrane(**row) for row in data["mumbranes"])
    factors = tuple(BookFactor(**{**row, "premise_ids": tuple(row["premise_ids"]), "premise_polarities": tuple(row.get("premise_polarities", ()))}) for row in data["factors"])
    return BookField(mumbranes, factors, tuple(data["positive_clamps"]), tuple(data.get("negative_clamps", [])), data["field_hash"], data.get("tenant_id", "b5"), data.get("reality_id", "textbook"))


def run(field_path: Path, questions_path: Path, output: Path) -> dict:
    field = load_field(field_path)
    questions = [BookQuestion(row["question_id"], row["target_id"], row["category"], "hidden", int(row["expected_depth"]), row.get("tenant_id", "b5"), row.get("reality_id", "textbook")) for row in (json.loads(line) for line in questions_path.read_text().splitlines() if line.strip())]
    rows = []
    for question in questions:
        frontier = route(field, question)
        routed = solve(field, question, frontier=frontier)
        full = solve(field, question)
        rows.append({"question_id": question.question_id, "routed": asdict(routed), "full": asdict(full), "frontier": asdict(frontier)})
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n")
    temporary.replace(output)
    return {"questions": len(rows), "field_hash": field.field_hash, "pid": os.getpid()}


def _deny_gold(event: str, args: tuple) -> None:
    if event == "open" and args:
        path = str(args[0])
        if "evaluator-gold" in path or path.endswith("-gold.jsonl"):
            raise PermissionError("B5_RUNTIME_GOLD_ACCESS_DENIED")


def main() -> None:
    sys.addaudithook(_deny_gold)
    parser = argparse.ArgumentParser()
    parser.add_argument("field", type=Path)
    parser.add_argument("questions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.field, args.questions, args.output), sort_keys=True))


if __name__ == "__main__":
    main()
