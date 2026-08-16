from __future__ import annotations

from pathlib import Path

from .attention import BatchedMiniLM
from .contracts import SentenceOccurrence, SentenceRetrievalResult, stable_hash
from .index import cosine, terms


class Retriever:
    def __init__(self, repository_root: Path) -> None:
        self.attention = BatchedMiniLM(repository_root)

    def query(
        self,
        query_id: str,
        query: str,
        generation_hash: str,
        sentences: tuple[SentenceOccurrence, ...],
        vectors: dict[str, tuple[float, ...]],
        *,
        vector: bool,
        limit: int = 16,
    ) -> SentenceRetrievalResult:
        query_terms = terms(query)
        query_vector: tuple[float, ...] = ()
        if vector:
            fake = SentenceOccurrence(query_id, "request", "request", 0, 0, 0, len(query.encode()), 0, len(query), query)
            geometry, _ = self.attention.encode((fake,), 64)
            query_vector = geometry[0].vector
        scored = []
        for row in sentences:
            overlap = len(query_terms & terms(row.exact_text)) / max(1, len(query_terms | terms(row.exact_text)))
            score = cosine(query_vector, vectors.get(row.sentence_id, ())) if vector else overlap
            scored.append((score, row.sentence_id, row))
        selected = sorted(scored, key=lambda item: (-item[0], item[1]))[:limit]
        return SentenceRetrievalResult(
            generation_hash, stable_hash((query_id, query)),
            tuple(item[1] for item in selected), tuple(item[0] for item in selected),
            tuple((item[2].source_id, item[2].byte_start, item[2].byte_end) for item in selected),
        )

