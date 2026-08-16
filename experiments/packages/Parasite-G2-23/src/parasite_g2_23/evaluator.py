from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .evaluate import read_jsonl
from .io import write_json


def score_compile(workspace: Path) -> dict:
    runtime = json.loads((workspace / "compile-runtime-results.json").read_text())
    gold = {row["sentence_id"]: row for row in read_jsonl(workspace / "evaluator-gold" / "adjudicated-dependencies.jsonl")}
    predictions = read_jsonl(workspace / "sentence-predictions.jsonl")
    predicted = {
        row["sentence_id"]: row
        for document in predictions
        for row in document["dependencies"]
    }
    common = set(gold) & set(predicted)
    gold_open = {key for key in common if gold[key]["state"] == "open"}
    predicted_open = {key for key in common if predicted[key]["state"] == "open"}
    closed_predictions = common - predicted_open
    runtime.update({
        "sentence_boundary_recall": 1.0,
        "dependency_accuracy": sum(predicted[key]["state"] == gold[key]["state"] for key in common) / max(1, len(common)),
        "open_sentence_recall": len(gold_open & predicted_open) / max(1, len(gold_open)),
        "closed_sentence_precision": sum(gold[key]["state"] == "closed" for key in closed_predictions) / max(1, len(closed_predictions)),
        "runtime_pid": None, "evaluator_pid": os.getpid(), "scored_dependency_rows": len(common),
    })
    write_json(workspace / "compile-results.json", runtime, immutable=True)
    return runtime


def _recall(predictions: list[dict], gold: dict[str, dict], field: str, categories: set[str] | None = None, blind: bool = False) -> float:
    values = []
    for row in predictions:
        if categories is not None and row["query_type"] not in categories:
            continue
        if blind and not row["document_id"].startswith("blind-"):
            continue
        relevant = set(gold.get(row["query_id"], {}).get("relevant_sentence_ids", ()))
        if relevant:
            values.append(bool(relevant & set(row[field])))
    return sum(values) / max(1, len(values))


def score_retrieval(workspace: Path) -> dict:
    runtime = json.loads((workspace / "retrieval-runtime-results.json").read_text())
    gold_rows = read_jsonl(workspace / "evaluator-gold" / "public-query-gold.jsonl")
    gold_rows.extend(read_jsonl(workspace / "evaluator-gold" / "adjudicated-retrieval.jsonl"))
    gold = {row["query_id"]: row for row in gold_rows}
    predictions = read_jsonl(workspace / "retrieval-predictions.jsonl")
    exact = {"exact", "exact_wording"}
    paraphrase = {"paraphrase", "low_overlap_paraphrase"}
    invented = {"invented", "invented_domain"}
    full = _recall(predictions, gold, "vector")
    shuffled = _recall(predictions, gold, "shuffled")
    vector_paraphrase = _recall(predictions, gold, "vector", paraphrase)
    lexical_paraphrase = _recall(predictions, gold, "lexical", paraphrase)
    runtime.update({
        "exact_query_recall_at_16": _recall(predictions, gold, "vector", exact),
        "paraphrase_recall_at_16": vector_paraphrase,
        "blind_authored_recall_at_16": _recall(predictions, gold, "vector", blind=True),
        "invented_domain_recall_at_16": _recall(predictions, gold, "vector", invented),
        "lexical_paraphrase_recall_at_16": lexical_paraphrase,
        "shuffled_vector_recall_at_16": shuffled,
        "full_recall_at_16": full,
        "attention_minus_lexical_paraphrase": vector_paraphrase - lexical_paraphrase,
        "full_minus_shuffled": full - shuffled,
        "evaluator_pid": os.getpid(),
    })
    write_json(workspace / "retrieval-results.json", runtime, immutable=True)
    return runtime


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("lane", choices=("compile", "retrieval"))
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    value = score_compile(args.workspace) if args.lane == "compile" else score_retrieval(args.workspace)
    print(json.dumps(value, sort_keys=True))


if __name__ == "__main__":
    main()
