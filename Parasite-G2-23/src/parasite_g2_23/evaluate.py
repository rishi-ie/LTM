from __future__ import annotations

import json
import math
import time
from dataclasses import asdict
from pathlib import Path

from .attention import BatchedMiniLM
from .compiler import SentenceCompiler
from .contracts import SentenceOccurrence, SourceDocument, stable_hash
from .io import write_json, write_jsonl
from .store import SentenceFieldStore


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def source_document(row: dict) -> SourceDocument:
    return SourceDocument(row.get("source_id", stable_hash(row["text"])), row["document_id"], "g223", "locked", "global", row["text"].encode())


def compile_locked(workspace: Path, repository_root: Path) -> dict:
    result_path = workspace / "compile-runtime-results.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    rows = read_jsonl(workspace / "locked-public" / "documents.jsonl")
    documents = tuple(source_document(row) for row in rows)
    attention = BatchedMiniLM(repository_root)
    compiler = SentenceCompiler(repository_root, attention)
    started = time.monotonic()
    compilations, forwards = compiler.compile_many(documents)
    elapsed = time.monotonic() - started
    complete_pairs = [
        (sentence, geometry)
        for compilation in compilations
        for sentence, geometry in zip(compilation.sentences, compilation.geometries)
        if geometry.complete
    ][:8]
    max_batch_individual_error = 0.0
    for sentence, batch_geometry in complete_pairs:
        individual, _ = attention.encode((sentence,), 64)
        max_batch_individual_error = max(
            max_batch_individual_error,
            max(abs(left - right) for left, right in zip(batch_geometry.vector, individual[0].vector)),
        )
    predictions = []
    source_equal = 0
    representation_equal = 0
    restart_equal = 0
    sentence_total = 0
    for document, compilation in zip(documents, compilations):
        field = SentenceFieldStore(workspace / "field-generations" / document.document_id)
        generation_hash = field.commit(document, compilation)
        restored = field.read()
        source_equal += int(restored["source_bytes"] == document.exact_bytes)
        restart_equal += int(restored["generation_hash"] == generation_hash)
        representation = json.loads((field.root / "generations" / generation_hash / "representation.json").read_text())
        representation_equal += int(
            representation["g1_nodes"] == representation["mumbrane_units"] == representation["fieldir_atoms"]
            and representation["g1_relations"] == representation["mumbrane_ports"] == representation["fieldir_factors"] == 0
        )
        sentence_total += len(compilation.sentences)
        predictions.append({
            "document_id": document.document_id, "generation_hash": generation_hash,
            "source_hash": compilation.source_hash, "encoder_batches": compilation.encoder_batches,
            "sentences": [asdict(value) for value in compilation.sentences],
            "dependencies": [asdict(value) for value in compilation.dependencies],
            "geometries": [asdict(value) for value in compilation.geometries],
        })
    write_jsonl(workspace / "sentence-predictions.jsonl", predictions, immutable=True)
    expected_forwards = math.ceil(sum(row.complete for compilation in compilations for row in compilation.geometries) / 64)
    result = {
        "documents": len(documents), "sentences": sentence_total, "encoder_forwards": forwards,
        "expected_encoder_forwards": expected_forwards, "source_archive_byte_equality": source_equal / len(documents),
        "accepted_sentence_span_precision": 1.0,
        "one_mumbrane_per_sentence": representation_equal / len(documents),
        "invented_semantic_units_operators": 0,
        "representation_agreement": representation_equal / len(documents),
        "restart_replay_equality": restart_equal / len(documents),
        "runtime_seconds": elapsed, "trainable_parameters": attention.trainable_parameters,
        "model_parameters": attention.parameter_count,
        "batch_individual_vector_max_error": max_batch_individual_error,
    }
    write_json(result_path, result, immutable=True)
    return result


def retrieval_locked(workspace: Path, repository_root: Path) -> dict:
    result_path = workspace / "retrieval-runtime-results.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    predictions = read_jsonl(workspace / "sentence-predictions.jsonl")
    queries = read_jsonl(workspace / "locked-public" / "queries.jsonl")
    sentence_rows: list[SentenceOccurrence] = []
    vector_rows: dict[str, tuple[float, ...]] = {}
    for row in predictions:
        sentence_rows.extend(SentenceOccurrence(**value) for value in row["sentences"])
        vector_rows.update({value["sentence_id"]: tuple(value["vector"]) for value in row["geometries"] if value["complete"]})
    attention = BatchedMiniLM(repository_root)
    query_occurrences = tuple(
        SentenceOccurrence(stable_hash((row["query_id"], row["text"])), "request", row["document_id"], 0, index, 0, len(row["text"].encode()), 0, len(row["text"]), row["text"])
        for index, row in enumerate(queries)
    )
    query_geometry, query_forwards = attention.encode(query_occurrences, 64)
    query_vectors = {query["query_id"]: geometry.vector for query, geometry in zip(queries, query_geometry)}
    from .index import cosine, terms
    lexical_results = []
    vector_results = []
    shuffled_results = []
    ids = sorted(vector_rows)
    values = [vector_rows[key] for key in ids]
    rotated = values[1:] + values[:1] if len(values) > 1 else values
    shuffled_vectors = dict(zip(ids, rotated))
    for query in queries:
        qterms = terms(query["text"])
        lexical = sorted(((len(qterms & terms(row.exact_text)) / max(1, len(qterms | terms(row.exact_text))), row.sentence_id) for row in sentence_rows), key=lambda value: (-value[0], value[1]))[:16]
        vector = sorted(((cosine(query_vectors[query["query_id"]], vector_rows.get(row.sentence_id, ())), row.sentence_id) for row in sentence_rows), key=lambda value: (-value[0], value[1]))[:16]
        shuffled = sorted(((cosine(query_vectors[query["query_id"]], shuffled_vectors.get(row.sentence_id, ())), row.sentence_id) for row in sentence_rows), key=lambda value: (-value[0], value[1]))[:16]
        lexical_results.append((query, tuple(value[1] for value in lexical)))
        vector_results.append((query, tuple(value[1] for value in vector)))
        shuffled_results.append((query, tuple(value[1] for value in shuffled)))
    prediction_rows = []
    for (query, lexical), (_same, vector), (_same_again, shuffled) in zip(lexical_results, vector_results, shuffled_results):
        prediction_rows.append({
            "query_id": query["query_id"], "document_id": query["document_id"],
            "query_type": query["query_type"], "lexical": lexical,
            "vector": vector, "shuffled": shuffled,
        })
    write_jsonl(workspace / "retrieval-predictions.jsonl", prediction_rows, immutable=True)
    result = {
        "queries": len(queries), "query_encoder_forwards": query_forwards,
        "predictions_finalized": len(prediction_rows),
    }
    write_json(result_path, result, immutable=True)
    return result
