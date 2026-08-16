from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


def stable_hash(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=list, separators=(",", ":")).encode()).hexdigest()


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
class Proposition:
    proposition_id: str
    kind: str
    text: str
    start: int
    end: int
    polarity: str
    modality: str
    attribution: str | None
    quoted: bool
    conditional: bool
    time: str | None
    opaque: bool


@dataclass(frozen=True, slots=True)
class DirectRelation:
    relation_id: str
    operator: str
    ports: tuple[tuple[str, str], ...]
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class ProposalTrace:
    head: str
    label: str
    confidence: float
    source_start: int
    source_end: int
    hidden_state_hash: str
    accepted: bool


@dataclass(frozen=True, slots=True)
class ParagraphCompilation:
    source_id: str
    source_hash: str
    exact_text: str
    sentence_spans: tuple[tuple[int, int], ...]
    propositions: tuple[Proposition, ...]
    direct_relations: tuple[DirectRelation, ...]
    unresolved_mentions: tuple[str, ...]
    disposition: str
    failures: tuple[str, ...]
    transaction_hash: str
    encoder_forwards: int
    hidden_state_hash: str
    trace: tuple[ProposalTrace, ...] = field(default_factory=tuple)
