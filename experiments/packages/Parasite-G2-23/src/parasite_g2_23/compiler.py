from __future__ import annotations

from pathlib import Path

from .attention import BatchedMiniLM
from .contracts import SentenceCompilation, SourceDocument, stable_hash
from .dependency import classify_dependency
from .segment import compile_occurrences


class SentenceCompiler:
    def __init__(self, repository_root: Path, attention: BatchedMiniLM | None = None) -> None:
        self.attention = attention or BatchedMiniLM(repository_root)

    def compile(self, document: SourceDocument) -> SentenceCompilation:
        sentences = compile_occurrences(document)
        if not sentences:
            raise ValueError("G223_EMPTY_DOCUMENT")
        dependencies = tuple(classify_dependency(row) for row in sentences)
        geometries, forwards = self.attention.encode(sentences, 64)
        payload = (document.source_hash, sentences, dependencies, geometries, forwards)
        return SentenceCompilation(
            document.source_hash, document.text, sentences, dependencies, geometries,
            stable_hash(payload), forwards,
        )

    def compile_many(self, documents: tuple[SourceDocument, ...]) -> tuple[tuple[SentenceCompilation, ...], int]:
        prepared = tuple((document, compile_occurrences(document)) for document in documents)
        all_sentences = tuple(sentence for _document, sentences in prepared for sentence in sentences)
        if not all_sentences:
            raise ValueError("G223_EMPTY_DOCUMENT_SET")
        all_geometries, forwards = self.attention.encode(all_sentences, 64)
        geometry_map = {row.sentence_id: row for row in all_geometries}
        compilations = []
        for document, sentences in prepared:
            if not sentences:
                raise ValueError("G223_EMPTY_DOCUMENT")
            dependencies = tuple(classify_dependency(row) for row in sentences)
            geometries = tuple(geometry_map[row.sentence_id] for row in sentences)
            payload = (document.source_hash, sentences, dependencies, geometries)
            compilations.append(SentenceCompilation(
                document.source_hash, document.text, sentences, dependencies, geometries,
                stable_hash(payload), 0,
            ))
        return tuple(compilations), forwards
