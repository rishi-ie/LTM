from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

from .core import Document, sentences

_SNLI = Path("/Users/rishi/work/ltm/experiments/packages/Parasite-G2-15/var/g2-15-r12/source-cache/snli.zip")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows))


def _snli_documents(offset: int = 0, field: str = "sentence1") -> list[dict]:
    if not _SNLI.exists(): raise FileNotFoundError("G224_SNLI_SOURCE_MISSING")
    with zipfile.ZipFile(_SNLI) as archive:
        name = next(item for item in archive.namelist() if item.endswith("snli_1.0_dev.jsonl"))
        rows = [json.loads(line) for line in archive.read(name).decode().splitlines() if line]
    premises = []
    seen = set()
    for row in rows:
        value = row.get(field, "").strip()
        if value and value not in seen:
            seen.add(value); premises.append(value)
        if len(premises) >= offset + 5_000: break
    premises = premises[offset : offset + 5_000]
    if len(premises) != 5_000: raise ValueError("G224_SNLI_SOURCE_SHORTAGE")
    documents = []
    for index in range(250):
        text = " ".join(premises[index * 20 : (index + 1) * 20])
        documents.append({"document_id": f"public-{index:03d}", "text": text, "source_id": hashlib.sha256(text.encode()).hexdigest(), "panel": "public_snli"})
    return documents


def _keywords(text: str) -> list[str]:
    stop = {"the", "a", "an", "is", "are", "was", "were", "and", "or", "of", "to", "in", "on", "with"}
    return [value for value in re.findall(r"[A-Za-z][A-Za-z'-]+", text.casefold()) if value not in stop][:5]


def _public_queries(documents: list[dict]) -> tuple[list[dict], list[dict]]:
    public, gold = [], []
    kinds = (["exact"] * 500) + (["paraphrase"] * 300) + (["invented_domain"] * 100) + (["context_dependent"] * 100)
    counter = 0
    for document_row in documents:
        document = Document(document_row["source_id"], document_row["document_id"], "g224", "locked", "global", document_row["text"].encode())
        for sentence in sentences(document):
            if counter == len(kinds): break
            kind = kinds[counter]
            query_id = f"public-q-{counter:04d}"
            words = " ".join(_keywords(sentence.exact_text))
            text = sentence.exact_text if kind == "exact" else f"Find the source sentence concerning {words}."
            public.append({"query_id": query_id, "document_id": document.document_id, "query_type": kind, "text": text})
            gold.append({"query_id": query_id, "answerable": True, "relevant_sentence_ids": [sentence.sentence_id]})
            counter += 1
        if counter == len(kinds): break
    if counter != len(kinds): raise ValueError("G224_PUBLIC_QUERY_SHORTAGE")
    return public, gold


def build(workspace: Path) -> dict:
    manifest = workspace / "corpus-manifest.json"
    if manifest.exists(): return json.loads(manifest.read_text())
    revision = "r2" if workspace.name.endswith("r2") else "r1"
    panel_root = Path(f"/private/tmp/g224-{revision}-blind")
    if not panel_root.exists() and revision == "r1": panel_root = Path("/private/tmp/g224-blind")
    blind_docs = read_jsonl(panel_root / "a" / "documents.jsonl") + read_jsonl(panel_root / "b" / "documents.jsonl")
    blind_queries = read_jsonl(panel_root / "a" / "queries.jsonl") + read_jsonl(panel_root / "b" / "queries.jsonl")
    if len(blind_docs) != 250 or len(blind_queries) != 1_000: raise ValueError("G224_BLIND_PANEL_INCOMPLETE")
    public_docs = _snli_documents(0, "sentence2") if revision == "r2" else _snli_documents()
    public_queries, public_gold = _public_queries(public_docs)
    all_docs = public_docs + blind_docs
    all_queries = public_queries + blind_queries
    sentence_count = sum(len(sentences(Document(row.get("source_id", hashlib.sha256(row["text"].encode()).hexdigest()), row["document_id"], "g224", "locked", "global", row["text"].encode()))) for row in all_docs)
    if sentence_count < 7_500: raise ValueError("G224_LOCKED_SENTENCE_SHORTAGE")
    write_jsonl(workspace / "locked-public" / "documents.jsonl", all_docs)
    # Answer locations are evaluator-only. Runtime sees text and a public type only.
    write_jsonl(workspace / "locked-public" / "queries.jsonl", [{key: value for key, value in row.items() if key != "document_id"} for row in all_queries])
    public_locations = {row["query_id"]: row["document_id"] for row in public_queries}
    write_jsonl(workspace / "evaluator-gold" / "public.jsonl", [{**row, "document_id": public_locations[row["query_id"]]} for row in public_gold])
    fixed = []
    for row in all_docs:
        document = Document(row.get("source_id", hashlib.sha256(row["text"].encode()).hexdigest()), row["document_id"], "g224", "locked", "global", row["text"].encode())
        fixed.append({"document_id": document.document_id, "source_hash": document.source_hash, "text": document.text, "sentences": [sentence.__dict__ if hasattr(sentence, "__dict__") else {field: getattr(sentence, field) for field in sentence.__dataclass_fields__} for sentence in sentences(document)]})
    write_jsonl(workspace / "annotation-input" / "fixed-sentences.jsonl", fixed)
    result = {"documents": len(all_docs), "public_documents": len(public_docs), "blind_documents": len(blind_docs), "queries": len(all_queries), "sentences": sentence_count, "source_sha256": hashlib.sha256(_SNLI.read_bytes()).hexdigest()}
    workspace.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(result, sort_keys=True, indent=2))
    return result
