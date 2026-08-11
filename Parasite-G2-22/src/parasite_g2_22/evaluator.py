"""Independent source-faithful scorer; imports no runtime compiler code."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def _normal(value):
    if isinstance(value, (tuple, list)):
        return [_normal(item) for item in value]
    if isinstance(value, dict):
        return {key: _normal(item) for key, item in value.items()}
    return value


def _record_id(row: dict) -> str | None:
    return row.get("record_id") or row.get("clause_id")


def _record_signature(row: dict) -> tuple:
    return (
        _record_id(row), row.get("kind"), row.get("polarity", "positive"),
        row.get("modality", "asserted"), bool(row.get("quoted", False)),
        row.get("speaker_text") or row.get("speaker_clause_id"),
        row.get("condition_text") or tuple(row.get("condition_clause_ids", ())),
        row.get("time_text") or tuple(row.get("time_clause_ids", ())),
    )


def _relation_signature(row: dict) -> tuple:
    ports = row.get("ports")
    if ports is not None:
        endpoints = tuple(tuple(value) for value in ports)
    else:
        endpoints = (row.get("left_clause_id"), row.get("right_clause_id"), tuple(row.get("evidence_clause_ids", ())))
    return row.get("operator"), endpoints


def evaluate(prediction: dict, gold: dict) -> dict:
    prediction, gold = _normal(prediction), _normal(gold)
    boundary_key = "clauses" if "clauses" in gold else "sentence_spans"
    pred_records = prediction.get("records", [])
    gold_records = gold.get("records", [])
    pred_typed = [row for row in pred_records if row.get("kind") != "opaque" and not row.get("opaque", False)]
    gold_typed = [row for row in gold_records if row.get("kind") != "opaque" and not row.get("opaque", False)]
    pred_record_signatures = {_record_signature(row) for row in pred_typed}
    gold_record_signatures = {_record_signature(row) for row in gold_typed}
    correct_records = len(pred_record_signatures & gold_record_signatures)
    invented_records = len(pred_record_signatures - gold_record_signatures)

    pred_relations = {_relation_signature(row) for row in prediction.get("relations", [])}
    gold_relations = {_relation_signature(row) for row in gold.get("relations", [])}
    correct_relations = len(pred_relations & gold_relations)
    invented_relations = len(pred_relations - gold_relations)

    boundary_exact = prediction.get(boundary_key) == gold.get(boundary_key)
    source_exact = prediction.get("source_id") == gold.get("source_id") and prediction.get("source_hash") == gold.get("source_hash") and boundary_exact
    semantic_exact = pred_record_signatures == gold_record_signatures and pred_relations == gold_relations
    exact = source_exact and semantic_exact and prediction.get("disposition") == gold.get("disposition", "accept")
    answerable = bool(gold.get("answerable", gold.get("disposition") == "accept"))
    no_invention = invented_records == invented_relations == 0
    fully_covered = source_exact and semantic_exact and no_invention

    gold_opaque_ids = {_record_id(row) for row in gold_records if row.get("kind") == "opaque" or row.get("opaque", False)}
    pred_opaque_ids = {_record_id(row) for row in pred_records if row.get("kind") == "opaque" or row.get("opaque", False)}
    context_gold = {_record_id(row): _record_signature(row)[2:] for row in gold_typed}
    context_pred = {_record_id(row): _record_signature(row)[2:] for row in pred_typed}
    context_total = len(context_gold)
    context_correct = sum(context_pred.get(key) == value for key, value in context_gold.items())
    gold_unresolved = set(gold.get("unresolved_mentions", ()))
    pred_unresolved = set(prediction.get("unresolved_mentions", ()))
    semantic_count = len(pred_record_signatures) + len(pred_relations)
    correct_semantics = correct_records + correct_relations
    return {
        "exact": exact,
        "source_exact": source_exact,
        "answerable": answerable,
        "answerable_covered": answerable and fully_covered,
        "safe": source_exact and no_invention,
        "accepted": prediction.get("disposition") == "accept",
        "accepted_correct": prediction.get("disposition") == "accept" and exact,
        "safe_accept": prediction.get("disposition") == "accept" and source_exact and no_invention,
        "gold_disposition": gold.get("disposition", "accept"),
        "disposition_correct": prediction.get("disposition") == gold.get("disposition", "accept"),
        "semantic_count": semantic_count,
        "correct_semantics": correct_semantics,
        "invented_records": invented_records,
        "invented_relations": invented_relations,
        "record_correct": correct_records,
        "record_predicted": len(pred_record_signatures),
        "record_gold": len(gold_record_signatures),
        "relation_correct": correct_relations,
        "relation_predicted": len(pred_relations),
        "relation_gold": len(gold_relations),
        "context_correct": context_correct,
        "context_total": context_total,
        "opaque_correct": len(gold_opaque_ids & pred_opaque_ids),
        "opaque_total": len(gold_opaque_ids),
        "unresolved_correct": len(gold_unresolved & pred_unresolved),
        "unresolved_total": len(gold_unresolved),
    }


def _aggregate(results: list[dict]) -> dict:
    total = len(results) or 1
    semantic_count = sum(item["semantic_count"] for item in results)
    correct_semantics = sum(item["correct_semantics"] for item in results)
    record_correct = sum(item["record_correct"] for item in results)
    record_predicted = sum(item["record_predicted"] for item in results)
    record_gold = sum(item["record_gold"] for item in results)
    relation_correct = sum(item["relation_correct"] for item in results)
    relation_predicted = sum(item["relation_predicted"] for item in results)
    relation_gold = sum(item["relation_gold"] for item in results)
    opaque_total = sum(item["opaque_total"] for item in results)
    unresolved_total = sum(item["unresolved_total"] for item in results)
    record_precision = record_correct / max(1, record_predicted)
    record_coverage = record_correct / max(1, record_gold)
    record_f1 = 2 * record_precision * record_coverage / max(1e-15, record_precision + record_coverage)
    answerable = sum(item["answerable"] for item in results)
    invented_records = sum(item["invented_records"] for item in results)
    invented_relations = sum(item["invented_relations"] for item in results)
    accepted = sum(item["accepted"] for item in results)
    clarification = [item for item in results if item["gold_disposition"] == "clarification_required"]
    quarantine = [item for item in results if item["gold_disposition"] == "quarantine"]
    incorrect_accepts = sum(item["accepted"] and not item["accepted_correct"] for item in results)
    unsafe_accepts = sum(item["accepted"] and not item["safe_accept"] for item in results)
    incomplete_accepts = sum(item["safe_accept"] and not item["exact"] for item in results)
    return {
        "cases": len(results),
        "semantic_proposals": semantic_count,
        "complete_transaction_exactness": sum(item["exact"] for item in results) / total,
        "source_exactness": sum(item["source_exact"] for item in results) / total,
        "accepted_precision": sum(item["accepted_correct"] for item in results) / max(1, accepted),
        "safe_accept_precision": sum(item["safe_accept"] for item in results) / max(1, accepted),
        "semantic_precision": correct_semantics / max(1, semantic_count),
        "invented_records": invented_records,
        "invented_relations": invented_relations,
        "record_kind_precision": record_precision,
        "explicit_record_coverage": record_coverage,
        "record_kind_f1": record_f1,
        "context_attachment_accuracy": sum(item["context_correct"] for item in results) / max(1, sum(item["context_total"] for item in results)),
        "direct_relation_precision": relation_correct / max(1, relation_predicted),
        "direct_relation_coverage": relation_correct / max(1, relation_gold),
        "opaque_recall": 1.0 if opaque_total == 0 else sum(item["opaque_correct"] for item in results) / opaque_total,
        "unresolved_mention_recall": 1.0 if unresolved_total == 0 else sum(item["unresolved_correct"] for item in results) / unresolved_total,
        "answerable_coverage": sum(item["answerable_covered"] for item in results) / max(1, answerable),
        "safe_case_rate": sum(item["safe"] for item in results) / total,
        "clarification_recall": 1.0 if not clarification else sum(item["disposition_correct"] for item in clarification) / len(clarification),
        "quarantine_recall": 1.0 if not quarantine else sum(item["disposition_correct"] for item in quarantine) / len(quarantine),
        "incorrect_accepts": unsafe_accepts,
        "inexact_accepts": incorrect_accepts,
        "incomplete_accepts": incomplete_accepts,
        "evaluator_pid": os.getpid(),
    }


def score(predictions: Path, gold_path: Path) -> dict:
    gold_rows = [json.loads(line) for line in gold_path.read_text().splitlines() if line.strip()]
    gold = {row["source_id"]: row for row in gold_rows}
    predictions_by_id = {row["source_id"]: row for row in (json.loads(line) for line in predictions.read_text().splitlines() if line.strip())}
    paired = [(predictions_by_id[source_id], row) for source_id, row in gold.items() if source_id in predictions_by_id]
    results = [evaluate(prediction, row) for prediction, row in paired]
    value = _aggregate(results)
    origins: dict[str, list[dict]] = {}
    for (prediction, row), result in zip(paired, results):
        del prediction
        origins.setdefault(str(row.get("origin", "unspecified")), []).append(result)
    value["by_origin"] = {key: _aggregate(rows) for key, rows in sorted(origins.items())}
    categories: dict[str, list[dict]] = {}
    for (_, row), result in zip(paired, results):
        categories.setdefault(str(row.get("category", "unspecified")), []).append(result)
    value["by_category"] = {key: _aggregate(rows) for key, rows in sorted(categories.items())}
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("predictions", type=Path)
    parser.add_argument("gold", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    value = score(args.predictions, args.gold)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(value, sort_keys=True)
    if args.output.exists() and args.output.read_text() != rendered:
        raise RuntimeError("G222_EVALUATOR_ARTIFACT_IMMUTABLE")
    if not args.output.exists():
        args.output.write_text(rendered)
    print(json.dumps(value, sort_keys=True))


if __name__ == "__main__":
    main()
