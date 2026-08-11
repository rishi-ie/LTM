from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .contracts import SentenceCompilation

_TOKEN = re.compile(r"[\w'-]+", re.UNICODE)


def terms(text: str) -> frozenset[str]:
    return frozenset(item.group(0).casefold() for item in _TOKEN.finditer(text) if len(item.group(0)) > 1)


def cosine(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / max(
        1e-12,
        math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right)),
    )


@dataclass(frozen=True, slots=True)
class DerivedIndex:
    lexical: tuple[tuple[str, tuple[str, ...]], ...]
    adjacency: tuple[tuple[str, str | None, str | None], ...]
    vectors: tuple[tuple[str, tuple[float, ...]], ...]

    def as_dict(self) -> dict:
        return {
            "lexical": [[key, list(value)] for key, value in self.lexical],
            "adjacency": [list(value) for value in self.adjacency],
            "vectors": [[key, list(value)] for key, value in self.vectors],
        }


def build_index(compilation: SentenceCompilation) -> DerivedIndex:
    lexical_map: dict[str, list[str]] = {}
    for row in compilation.sentences:
        for token in terms(row.exact_text):
            lexical_map.setdefault(token, []).append(row.sentence_id)
    adjacency = tuple(
        (
            row.sentence_id,
            compilation.sentences[index - 1].sentence_id if index else None,
            compilation.sentences[index + 1].sentence_id if index + 1 < len(compilation.sentences) else None,
        )
        for index, row in enumerate(compilation.sentences)
    )
    return DerivedIndex(
        tuple((key, tuple(sorted(value))) for key, value in sorted(lexical_map.items())),
        adjacency,
        tuple((row.sentence_id, row.vector) for row in compilation.geometries if row.complete),
    )

