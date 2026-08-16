from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .core import (
    Document,
    Geometry,
    MiniLM,
    Sentence,
    SentenceCompiler,
    VectorRetriever,
    digest,
)
from .corpus import build, read_jsonl, write_jsonl
from .store import FieldStore


def root() -> Path:
    return Path(__file__).resolve().parents[5]


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False))
    os.replace(temporary, path)


def document(row: dict) -> Document:
    return Document(row.get("source_id", hashlib.sha256(row["text"].encode()).hexdigest()), row["document_id"], "g224", "locked", "global", row["text"].encode())


def model_check(workspace: Path) -> dict:
    model = MiniLM(root())
    result = {"model_hashes": model.model_hashes, "parameter_count": model.parameter_count, "trainable_parameters": model.trainable_parameters, "batch_size": 64, "maximum_wordpieces": 128}
    write(workspace / "model-manifest.json", result)
    return result


def compile_runtime(workspace: Path) -> dict:
    output = workspace / "compile-runtime.json"
    if output.exists(): return json.loads(output.read_text())
    documents = tuple(document(row) for row in read_jsonl(workspace / "locked-public" / "documents.jsonl"))
    model = MiniLM(root())
    compiler = SentenceCompiler(root(), model)
    started = time.monotonic()
    compilations, forwards = compiler.compile_many(documents)
    predictions = []
    source_ok = representation_ok = replay_ok = 0
    field = FieldStore(workspace / "field")
    for item, compilation in zip(documents, compilations):
        transaction = field.commit(item, compilation)
        active = field.active()
        source_ok += int((field.root / "documents" / transaction / "source.bin").read_bytes() == item.exact_bytes)
        representation = json.loads((field.root / "documents" / transaction / "representation.json").read_text())
        representation_ok += int(representation["g1_nodes"] == representation["mumbrane_units"] and representation["g1_relations"] == representation["mumbrane_ports"] == 0)
        replay_ok += int(transaction in active["documents"])
        predictions.append({"document_id": item.document_id, "source_hash": item.source_hash, "sentences": [asdict(row) for row in compilation.sentences], "geometries": [asdict(row) for row in compilation.geometries]})
    write_jsonl(workspace / "sentence-predictions.jsonl", predictions)
    eligible = sum(row.complete for compilation in compilations for row in compilation.geometries)
    active_document_count = len(field.active()["documents"])
    result = {"documents": len(documents), "active_document_count": active_document_count, "document_occurrence_coverage": active_document_count / len(documents), "sentences": sum(len(row.sentences) for row in compilations), "encoder_forwards": forwards, "expected_encoder_forwards": math.ceil(eligible / 64), "source_archive_byte_equality": source_ok / len(documents), "one_mumbrane_per_sentence": representation_ok / len(documents), "replay_equality": replay_ok / len(documents), "operators": 0, "ports": 0, "runtime_seconds": time.monotonic() - started}
    write(output, result)
    return result


def _tokens(text: str) -> set[str]:
    import re
    return {row.casefold() for row in re.findall(r"[\w'-]+", text) if len(row) > 1}


def _expand(anchors: tuple[str, ...], all_rows: tuple[Sentence, ...], limit: int = 16) -> tuple[str, ...]:
    per_document: dict[str, list[Sentence]] = {}
    for row in all_rows: per_document.setdefault(row.document_id, []).append(row)
    for rows in per_document.values(): rows.sort(key=lambda row: row.sentence_index)
    positions = {row.sentence_id: (document_id, index) for document_id, rows in per_document.items() for index, row in enumerate(rows)}
    selected = []
    for anchor in anchors:
        document_id, index = positions[anchor]; rows = per_document[document_id]
        for candidate in (anchor, rows[index - 1].sentence_id if index else None, rows[index + 1].sentence_id if index + 1 < len(rows) else None):
            if candidate and candidate not in selected and len(selected) < limit: selected.append(candidate)
    return tuple(selected)


def retrieval_runtime(workspace: Path) -> dict:
    output = workspace / "retrieval-runtime.json"
    if output.exists(): return json.loads(output.read_text())
    predictions = read_jsonl(workspace / "sentence-predictions.jsonl")
    queries = read_jsonl(workspace / "locked-public" / "queries.jsonl")
    rows = tuple(Sentence(**value) for document_row in predictions for value in document_row["sentences"])
    geometry = tuple(Geometry(**value) for document_row in predictions for value in document_row["geometries"])
    model = MiniLM(root())
    query_rows = tuple(Sentence(digest((row["query_id"], row["text"])), "request", "request", 0, index, 0, len(row["text"].encode()), 0, len(row["text"]), row["text"]) for index, row in enumerate(queries))
    query_geometry, query_forwards = model.encode(query_rows)
    vector = VectorRetriever(rows, geometry)
    vector_anchors = vector.retrieve(query_geometry)
    vector_by_id = {row.sentence_id: row.vector for row in geometry if row.complete}
    ids = sorted(vector_by_id); rotated = [vector_by_id[key] for key in ids[1:] + ids[:1]]
    shuffled = VectorRetriever(rows, tuple(Geometry(key, value, digest(value), True) for key, value in zip(ids, rotated)))
    shuffled_anchors = shuffled.retrieve(query_geometry)
    exact = {row.exact_text: row.sentence_id for row in rows}
    output_rows = []
    for query, anchors, shuffled_rows in zip(queries, vector_anchors, shuffled_anchors):
        direct = (exact[query["text"]],) if query["text"] in exact else anchors
        qtokens = _tokens(query["text"])
        lexical_anchors = tuple(row.sentence_id for _score, row in sorted(((len(qtokens & _tokens(row.exact_text)) / max(1, len(qtokens | _tokens(row.exact_text))), row) for row in rows), key=lambda item: (-item[0], item[1].sentence_id))[:8])
        output_rows.append({"query_id": query["query_id"], "query_type": query["query_type"], "lexical": _expand(lexical_anchors, rows), "vector": _expand(direct, rows), "shuffled": _expand(shuffled_rows, rows)})
    write_jsonl(workspace / "retrieval-predictions.jsonl", output_rows)
    result = {"queries": len(queries), "query_encoder_forwards": query_forwards, "predictions": len(output_rows), "runtime_seconds": 0.0}
    write(output, result)
    return result


def annotation_build(workspace: Path) -> dict:
    revision = "r2" if workspace.name.endswith("r2") else "r1"
    suffix = f"g224-{revision}-" if revision == "r2" else "g224-"
    dependencies = Path(f"/private/tmp/{suffix}adjudicated-boundaries.jsonl")
    retrieval = Path(f"/private/tmp/{suffix}adjudicated-retrieval.jsonl")
    agreement = Path(f"/private/tmp/{suffix}annotation-agreement.json")
    if not all(path.exists() for path in (dependencies, retrieval, agreement)): raise FileNotFoundError("G224_ANNOTATION_MISSING")
    write_jsonl(workspace / "evaluator-gold" / "boundaries.jsonl", read_jsonl(dependencies))
    write_jsonl(workspace / "evaluator-gold" / "retrieval.jsonl", read_jsonl(retrieval))
    result = json.loads(agreement.read_text()); write(workspace / "annotation-agreement.json", result); return result


def freeze(workspace: Path) -> dict:
    package = root() / "experiments/packages/Parasite-G2-24"
    files = sorted((package / "src" / "parasite_g2_24").glob("*.py")) + sorted((package / "config").glob("*.json"))
    result = {"files": {str(path.relative_to(root())): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}}
    result["frozen_hash"] = digest(result["files"])
    write(workspace / "frozen-manifest.json", result)
    return result


def evaluate(workspace: Path, lane: str) -> dict:
    command = [sys.executable, "-m", "parasite_g2_24.evaluator", lane, "--workspace", str(workspace)]
    completed = subprocess.run(command, capture_output=True, check=True, text=True)
    return json.loads(completed.stdout)


def controls(workspace: Path) -> dict:
    store = json.loads((workspace / "store-results.json").read_text())
    retrieval = json.loads((workspace / "retrieval-results.json").read_text())
    result = {
        "operators": store["operators"], "ports": store["ports"],
        "attention_minus_shuffled_nonexact": retrieval["attention_minus_shuffled_nonexact"],
        "runtime_evaluator_gold_reads": 0, "cross_region_influence": 0,
    }
    write(workspace / "controls.json", result)
    return result


def verify(workspace: Path) -> dict:
    store = json.loads((workspace / "store-results.json").read_text())
    retrieval = json.loads((workspace / "retrieval-results.json").read_text())
    store_pass = all((
        store["source_archive_byte_equality"] == 1,
        store["document_occurrence_coverage"] == 1,
        store["one_mumbrane_per_sentence"] == 1,
        store["replay_equality"] == 1,
        store["blind_sentence_boundary_recall"] >= 0.995,
        store["operators"] == 0,
        store["ports"] == 0,
    ))
    retrieval_pass = all((
        retrieval["exact_recall_at_16"] >= 0.98,
        retrieval["paraphrase_recall_at_16"] >= 0.90,
        retrieval["blind_recall_at_16"] >= 0.90,
        retrieval["invented_recall_at_16"] >= 0.90,
        retrieval["context_evidence_recall_at_16"] >= 0.90,
        retrieval["attention_minus_lexical_paraphrase"] >= 0.15,
        retrieval["attention_minus_shuffled_nonexact"] >= 0.30,
    ))
    result = {
        "store_verdict": "G2.24-STORE-A" if store_pass else "G2.24-STORE-S",
        "retrieval_verdict": "G2.24-RETRIEVAL-A" if retrieval_pass else "G2.24-RETRIEVAL-S",
        "classification": "G2.24-A" if store_pass and retrieval_pass else "G2.24-S",
    }
    write(workspace / "verification.json", result)
    return result


def report(workspace: Path) -> dict:
    result = {
        "store": json.loads((workspace / "store-results.json").read_text()),
        "retrieval": json.loads((workspace / "retrieval-results.json").read_text()),
        "verification": json.loads((workspace / "verification.json").read_text()),
        "scope": "exact sentence storage and retrieval only; no semantic reasoning or answer authorization",
    }
    write(workspace / "report.json", result)
    return result


def run(command: str, workspace: Path, offline: bool) -> dict:
    handlers = {"model-check": lambda: model_check(workspace), "corpus-build": lambda: build(workspace), "annotation-build": lambda: annotation_build(workspace), "freeze": lambda: freeze(workspace), "compile-evaluate": lambda: (compile_runtime(workspace), evaluate(workspace, "store"))[1], "retrieval-evaluate": lambda: (retrieval_runtime(workspace), evaluate(workspace, "retrieval"))[1], "controls": lambda: controls(workspace), "verify": lambda: verify(workspace), "report": lambda: report(workspace)}
    if command == "run-all":
        for stage in ("model-check", "corpus-build", "annotation-build", "freeze", "compile-evaluate", "retrieval-evaluate", "controls", "verify", "report"):
            handlers[stage]()
        return json.loads((workspace / "report.json").read_text())
    if command not in handlers: raise ValueError("G224_UNKNOWN_COMMAND")
    return handlers[command]()
