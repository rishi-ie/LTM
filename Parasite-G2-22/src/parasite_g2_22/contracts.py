from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


def stable_hash(value: object) -> str:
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
class RecordProposal:
    local_id: str
    text: str
    occurrence: int
    kind: str


@dataclass(frozen=True, slots=True)
class ContextProposal:
    record_id: str
    polarity: str = "positive"
    modality: str = "asserted"
    quoted: bool = False
    speaker_text: str | None = None
    condition_text: str | None = None
    time_text: str | None = None


@dataclass(frozen=True, slots=True)
class RelationProposal:
    operator: str
    left_record_id: str
    right_record_id: str
    evidence_text: str
    occurrence: int


@dataclass(frozen=True, slots=True)
class SimpleCompilationProposal:
    records: tuple[RecordProposal, ...]
    contexts: tuple[ContextProposal, ...]
    relations: tuple[RelationProposal, ...]
    unresolved_mentions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CompiledRecord:
    record_id: str
    kind: str
    text: str
    start: int
    end: int
    polarity: str
    modality: str
    quoted: bool
    speaker_text: str | None
    condition_text: str | None
    time_text: str | None
    opaque: bool


@dataclass(frozen=True, slots=True)
class CompiledRelation:
    relation_id: str
    operator: str
    ports: tuple[tuple[str, str], ...]
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class StageTrace:
    stage: str
    call_count: int
    raw_output_hash: str
    disposition: str
    failure: str | None = None


@dataclass(frozen=True, slots=True)
class ParagraphCompilation:
    source_id: str
    source_hash: str
    exact_text: str
    sentence_spans: tuple[tuple[int, int], ...]
    records: tuple[CompiledRecord, ...]
    relations: tuple[CompiledRelation, ...]
    unresolved_mentions: tuple[str, ...]
    disposition: str
    failures: tuple[str, ...]
    transaction_hash: str
    model_calls: int
    trace: tuple[StageTrace, ...] = field(default_factory=tuple)
