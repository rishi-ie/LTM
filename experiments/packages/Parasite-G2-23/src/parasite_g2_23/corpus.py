from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .contracts import SourceDocument, stable_hash
from .io import write_json, write_jsonl
from .segment import compile_occurrences

SOURCE_CACHE = Path("/Users/rishi/work/ltm/experiments/packages/Parasite-G2-15/var/g2-15-r12/source-cache/proofwriter.jsonl")


def _proofwriter_documents(limit: int, offset: int = 0) -> list[dict]:
    found: dict[str, str] = {}
    for line in SOURCE_CACHE.read_text().splitlines():
        row = json.loads(line)
        value = row.get("translation", {}).get("en", "")
        match = re.search(r"\$context\$\s*=\s*(.*)$", value)
        if not match:
            continue
        context = match.group(1).strip()
        parts = [part.strip() for part in re.split(r"\bsent\d+:\s*", context) if part.strip()]
        if len(parts) < 10:
            continue
        text = " ".join(parts)
        digest = hashlib.sha256(text.encode()).hexdigest()
        found.setdefault(digest, text)
        if len(found) >= offset + limit:
            break
    selected = list(found.items())[offset : offset + limit]
    return [{"document_id": f"public-{index:03d}", "source_id": digest, "text": text, "panel": "public"} for index, (digest, text) in enumerate(selected)]


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _blind_paths() -> tuple[Path, ...]:
    return (Path("/private/tmp/g223-blind-a-docs.jsonl"), Path("/private/tmp/g223-blind-b-docs.jsonl"))


def _blind_query_paths() -> tuple[Path, ...]:
    return (Path("/private/tmp/g223-blind-a-queries.jsonl"), Path("/private/tmp/g223-blind-b-queries.jsonl"))


def _source_document(row: dict) -> SourceDocument:
    text = row["text"]
    return SourceDocument(row.get("source_id", stable_hash(text)), row["document_id"], "g223", "locked", "global", text.encode())


def _public_queries(documents: list[dict]) -> tuple[list[dict], list[dict]]:
    public: list[dict] = []
    gold: list[dict] = []
    category_counts = {"exact": 0, "paraphrase": 0, "invented": 0, "open_reference": 0, "unanswerable": 0}
    targets = {"exact": 250, "paraphrase": 350, "invented": 150, "open_reference": 150, "unanswerable": 100}
    for doc in documents:
        source = _source_document(doc)
        sentences = compile_occurrences(source)
        eligible = list(sentences[: min(10, len(sentences))])
        for position, sentence in enumerate(eligible):
            if category_counts["exact"] < targets["exact"]:
                category = "exact"; text = sentence.exact_text
            elif category_counts["paraphrase"] < targets["paraphrase"]:
                category = "paraphrase"; text = "Find the passage about " + " ".join(sorted(_keywords(sentence.exact_text))[:4]) + "."
            elif category_counts["invented"] < targets["invented"]:
                category = "invented"; text = "Which stored statement contains " + " and ".join(sorted(_keywords(sentence.exact_text))[:2]) + "?"
            elif category_counts["open_reference"] < targets["open_reference"]:
                category = "open_reference"; text = "Retrieve the context for: " + sentence.exact_text
            else:
                continue
            query_id = f"public-query-{len(public):04d}"
            public.append({"query_id": query_id, "document_id": doc["document_id"], "query_type": category, "text": text})
            gold.append({"query_id": query_id, "relevant_sentence_ids": [sentence.sentence_id], "answerable": True})
            category_counts[category] += 1
        if all(category_counts[key] >= targets[key] for key in ("exact", "paraphrase", "invented", "open_reference")):
            break
    for index in range(targets["unanswerable"]):
        doc = documents[index % len(documents)]
        query_id = f"public-query-{len(public):04d}"
        public.append({"query_id": query_id, "document_id": doc["document_id"], "query_type": "unanswerable", "text": f"Where is the nonexistent zorynth-{index} calibration described?"})
        gold.append({"query_id": query_id, "relevant_sentence_ids": [], "answerable": False})
        category_counts["unanswerable"] += 1
    return public, gold


def _keywords(text: str) -> frozenset[str]:
    stop = {"the", "a", "an", "is", "are", "was", "were", "if", "then", "all", "and", "or", "not", "to", "of", "in"}
    return frozenset(word.casefold() for word in re.findall(r"[A-Za-z][A-Za-z'-]+", text) if word.casefold() not in stop)


def build_corpus(workspace: Path) -> dict:
    manifest_path = workspace / "corpus-manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    if not SOURCE_CACHE.is_file():
        raise FileNotFoundError("G223_PUBLIC_SOURCE_MISSING")
    public_documents = _proofwriter_documents(250)
    blind_documents: list[dict] = []
    for path in _blind_paths():
        if path.is_file():
            blind_documents.extend(_read_jsonl(path))
    if len(blind_documents) != 250:
        raise ValueError(f"G223_BLIND_DOCUMENT_COUNT:{len(blind_documents)}")
    documents = public_documents + blind_documents
    public_queries, public_gold = _public_queries(public_documents)
    blind_queries: list[dict] = []
    for path in _blind_query_paths():
        if path.is_file():
            blind_queries.extend(_read_jsonl(path))
    if len(blind_queries) != 1000:
        raise ValueError(f"G223_BLIND_QUERY_COUNT:{len(blind_queries)}")
    write_jsonl(workspace / "locked-public" / "documents.jsonl", documents, immutable=True)
    write_jsonl(workspace / "locked-public" / "queries.jsonl", public_queries + blind_queries, immutable=True)
    write_jsonl(workspace / "evaluator-gold" / "public-query-gold.jsonl", public_gold, immutable=True)
    fixed = []
    for row in documents:
        source = _source_document(row)
        fixed.append({
            "document_id": row["document_id"], "source_hash": source.source_hash,
            "sentences": [
                {"sentence_id": item.sentence_id, "text": item.exact_text, "byte_start": item.byte_start,
                 "byte_end": item.byte_end, "character_start": item.character_start, "character_end": item.character_end}
                for item in compile_occurrences(source)
            ],
        })
    write_jsonl(workspace / "annotation-input" / "fixed-sentences.jsonl", fixed, immutable=True)
    manifest = {
        "documents": len(documents), "public_documents": len(public_documents), "blind_documents": len(blind_documents),
        "sentences": sum(len(row["sentences"]) for row in fixed), "queries": len(public_queries) + len(blind_queries),
        "public_queries": len(public_queries), "blind_queries": len(blind_queries),
        "source_cache_sha256": hashlib.sha256(SOURCE_CACHE.read_bytes()).hexdigest(),
        "methodology": "250 deterministic ProofWriter contexts plus 250 independently authored documents",
    }
    write_json(manifest_path, manifest, immutable=True)
    return manifest
