from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ParagraphRequest:
    tenant_id: str
    reality_id: str
    source_id: str
    source_hash: str
    text: str
    scope_key: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None


@dataclass(frozen=True, slots=True)
class HeadPrediction:
    head: str
    label: str
    start: int
    end: int
    confidence: float
    hidden_state_hash: str
    accepted: bool


@dataclass(frozen=True, slots=True)
class Record:
    record_id: str
    kind: str
    text: str
    start: int
    end: int
    polarity: str
    modality: str
    quoted: bool
    speaker: str | None
    opaque: bool = False


@dataclass(frozen=True, slots=True)
class DirectRelation:
    relation_id: str
    operator: str
    ports: tuple[tuple[str, str], ...]
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class ParagraphCompilation:
    source_id: str
    source_hash: str
    exact_text: str
    sentence_spans: tuple[tuple[int, int], ...]
    records: tuple[Record, ...]
    direct_relations: tuple[DirectRelation, ...]
    unresolved_mentions: tuple[str, ...]
    opaque_spans: tuple[tuple[int, int], ...]
    disposition: str
    failures: tuple[str, ...]
    transaction_hash: str
    encoder_forwards: int
    hidden_state_hash: str = ""
    head_trace: tuple[HeadPrediction, ...] = ()


@dataclass(frozen=True, slots=True)
class LookupResult:
    disposition: str
    records: tuple[Record, ...]
    relations: tuple[DirectRelation, ...]
    failure_codes: tuple[str, ...] = ()
