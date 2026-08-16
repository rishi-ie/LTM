from __future__ import annotations

import argparse
import json
from pathlib import Path

from .corpus import read_jsonl


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, sort_keys=True, indent=2))


def store(workspace: Path) -> dict:
    runtime = json.loads((workspace / "compile-runtime.json").read_text())
    blind = read_jsonl(workspace / "evaluator-gold" / "boundaries.jsonl")
    boundary = sum(bool(row["valid"]) for row in blind) / max(1, len(blind))
    result = {**runtime, "blind_sentence_boundary_recall": boundary, "evaluator_process": True}
    write(workspace / "store-results.json", result)
    return result


def _recall(rows: list[dict], gold: dict[str, dict], field: str, kinds: set[str] | None = None) -> float:
    values = []
    for row in rows:
        if kinds and row["query_type"] not in kinds: continue
        relevant = set(gold.get(row["query_id"], {}).get("relevant_sentence_ids", ()))
        if relevant: values.append(bool(relevant & set(row[field])))
    return sum(values) / max(1, len(values))


def retrieval(workspace: Path) -> dict:
    runtime = json.loads((workspace / "retrieval-runtime.json").read_text())
    rows = read_jsonl(workspace / "retrieval-predictions.jsonl")
    gold_rows = read_jsonl(workspace / "evaluator-gold" / "public.jsonl") + read_jsonl(workspace / "evaluator-gold" / "retrieval.jsonl")
    gold = {row["query_id"]: row for row in gold_rows}
    paraphrase = {"paraphrase", "low_overlap_paraphrase"}
    invented = {"invented_domain"}
    context = {"context_dependent"}
    result = {
        **runtime,
        "exact_recall_at_16": _recall(rows, gold, "vector", {"exact", "exact_wording"}),
        "paraphrase_recall_at_16": _recall(rows, gold, "vector", paraphrase),
        "blind_recall_at_16": _recall([row for row in rows if row["query_id"].startswith("g224-")], gold, "vector"),
        "invented_recall_at_16": _recall(rows, gold, "vector", invented),
        "context_evidence_recall_at_16": _recall(rows, gold, "vector", context),
        "attention_minus_lexical_paraphrase": _recall(rows, gold, "vector", paraphrase) - _recall(rows, gold, "lexical", paraphrase),
        "attention_minus_shuffled_nonexact": _recall(rows, gold, "vector", paraphrase | invented | context) - _recall(rows, gold, "shuffled", paraphrase | invented | context),
        "evaluator_process": True,
    }
    write(workspace / "retrieval-results.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("lane", choices=("store", "retrieval"))
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    value = store(args.workspace) if args.lane == "store" else retrieval(args.workspace)
    print(json.dumps(value, sort_keys=True))


if __name__ == "__main__": main()
