from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass


def plain(value: object) -> object:
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    return value


def stable_hash(value: object) -> str:
    payload = json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class SourceDocument:
    source_id: str
    document_id: str
    tenant_id: str
    reality_id: str
    scope_key: str
    exact_bytes: bytes
    valid_from: int | None = None
    valid_to: int | None = None

    @property
    def source_hash(self) -> str:
        return hashlib.sha256(self.exact_bytes).hexdigest()

    @property
    def text(self) -> str:
        return self.exact_bytes.decode("utf-8", errors="strict")


@dataclass(frozen=True, slots=True)
class SentenceOccurrence:
    sentence_id: str
    source_id: str
    document_id: str
    paragraph_index: int
    sentence_index: int
    byte_start: int
    byte_end: int
    character_start: int
    character_end: int
    exact_text: str


@dataclass(frozen=True, slots=True)
class SentenceDependency:
    sentence_id: str
    state: str
    reason_codes: tuple[str, ...]
    cue_spans: tuple[tuple[int, int], ...]

    def __post_init__(self) -> None:
        if self.state not in {"open", "closed"}:
            raise ValueError("G223_INVALID_DEPENDENCY_STATE")
        if self.state == "closed" and (self.reason_codes or self.cue_spans):
            raise ValueError("G223_CLOSED_WITH_CUES")


@dataclass(frozen=True, slots=True)
class SentenceGeometry:
    sentence_id: str
    model_revision: str
    vector: tuple[float, ...]
    vector_hash: str
    complete: bool


@dataclass(frozen=True, slots=True)
class SentenceCompilation:
    source_hash: str
    exact_text: str
    sentences: tuple[SentenceOccurrence, ...]
    dependencies: tuple[SentenceDependency, ...]
    geometries: tuple[SentenceGeometry, ...]
    transaction_hash: str
    encoder_batches: int


@dataclass(frozen=True, slots=True)
class SentenceRetrievalResult:
    generation_hash: str
    request_hash: str
    candidate_sentence_ids: tuple[str, ...]
    scores: tuple[float, ...]
    source_provenance: tuple[tuple[str, int, int], ...]

