from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from .contracts import RetrievedSource, SemanticQuery, SemanticSourceMumbrane, stable_hash
from .segment import segment_source, source_hash


def _active_path(root: Path) -> Path: return root / "active-generation"


class SemanticIndex:
    def __init__(self, root: Path, embedder):
        self.root = root; self.embedder = embedder; self.root.mkdir(parents=True, exist_ok=True)

    def compile(self, source_id: str, text: str, *, tenant: str = "default", reality: str = "standard", scope: str = "global", metadata: dict | None = None) -> tuple[SemanticSourceMumbrane, ...]:
        metadata = metadata or {}; sh = source_hash(text)
        blocks = segment_source(text, max_wordpieces=512)
        vectors = self.embedder.encode([row[0] for row in blocks])
        out = []
        for i, ((block, start, end), vector) in enumerate(zip(blocks, vectors)):
            out.append(SemanticSourceMumbrane(
                f"{source_id}:{i}", block, start, end, source_id, sh, tuple(float(x) for x in vector),
                metadata.get("minimal_kind", "statement"), int(metadata.get("polarity", 0)), metadata.get("modality", "asserted"),
                metadata.get("attribution", "source"), tenant, reality, scope, metadata.get("valid_from"), metadata.get("valid_to"),
                stable_hash({"source_hash": sh, "start": start, "end": end}),
            ))
        return tuple(out)

    def commit(self, records: tuple[SemanticSourceMumbrane, ...], *, generation: str | None = None) -> str:
        if not records: raise ValueError("empty generation")
        generation = generation or stable_hash([r.mumbrane_id for r in records])[:24]
        target = self.root / "generations" / generation; target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists(): raise FileExistsError("GENERATION_EXISTS")
        staging = Path(tempfile.mkdtemp(prefix="a3-", dir=self.root))
        try:
            committed = tuple(replace(r, generation=generation) for r in records)
            rows = [asdict(r) for r in committed]
            (staging / "source-mumbranes.jsonl").write_text("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
            (staging / "manifest.json").write_text(json.dumps({"generation": generation, "count": len(records), "hash": stable_hash(rows)}, sort_keys=True) + "\n", encoding="utf-8")
            target.parent.mkdir(exist_ok=True); os.replace(staging, target)
            pointer = self.root / "active-generation.tmp"; pointer.write_text(generation + "\n", encoding="utf-8"); os.replace(pointer, _active_path(self.root))
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return generation

    def load(self, generation: str | None = None) -> tuple[SemanticSourceMumbrane, ...]:
        generation = generation or _active_path(self.root).read_text().strip()
        path = self.root / "generations" / generation / "source-mumbranes.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        return tuple(SemanticSourceMumbrane(**row) for row in rows)

    def retrieve(self, query: SemanticQuery, *, top_k: int = 10) -> tuple[RetrievedSource, ...]:
        records = tuple(r for r in self.load() if r.tenant == query.tenant and r.reality == query.reality and r.scope in {query.scope, "global"} and (query.valid_at is None or (r.valid_from is None or r.valid_from <= query.valid_at) and (r.valid_to is None or query.valid_at <= r.valid_to)))
        if not records: return ()
        q = self.embedder.encode([query.text])[0]; matrix = np.asarray([r.semantic_vector for r in records], dtype=np.float32)
        scores = matrix @ q; seen: set[tuple[str, int, int]] = set(); result = []
        for index in np.argsort(-scores):
            record = records[int(index)]; key = (record.source_hash, record.source_start, record.source_end)
            if key in seen: continue
            seen.add(key); result.append(RetrievedSource(record.mumbrane_id, record.exact_text, float(scores[index]), record.generation, record.provenance_hash, record.source_hash))
            if len(result) >= top_k: break
        return tuple(result)
