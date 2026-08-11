from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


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
    raw_output: str | None = None


@dataclass(frozen=True, slots=True)
class VerifierDecision:
    element_type: str
    element_id: str
    action: str
    reason: str
    proposal_hash: str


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


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    source_id: str
    tenant_id: str
    reality_id: str
    exact_bytes: bytes
    source_sha256: str
    session_id: str | None = None
    scope_key: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    authority_category: str = "supplied"

    def __post_init__(self) -> None:
        if hashlib.sha256(self.exact_bytes).hexdigest() != self.source_sha256:
            raise ValueError("SOURCE_HASH_MISMATCH")
        if not all((self.source_id, self.tenant_id, self.reality_id, self.scope_key)):
            raise ValueError("SOURCE_ENVELOPE_IDENTITY_REQUIRED")
        if self.valid_from is not None and self.valid_to is not None and self.valid_from > self.valid_to:
            raise ValueError("SOURCE_VALIDITY_INVALID")

    @property
    def text(self) -> str:
        try:
            return self.exact_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("SOURCE_NOT_UTF8") from exc


@dataclass(frozen=True, slots=True)
class ClauseOccurrence:
    clause_id: str
    document_id: str
    paragraph_index: int
    sentence_index: int
    byte_start: int
    byte_end: int
    character_start: int
    character_end: int
    exact_text: str


@dataclass(frozen=True, slots=True)
class RecordDecision:
    clause_id: str
    kind: str
    polarity: str = "positive"
    modality: str = "asserted"
    quoted: bool = False
    speaker_clause_id: str | None = None
    condition_clause_ids: tuple[str, ...] = ()
    time_clause_ids: tuple[str, ...] = ()
    confidence: float = 0.0


@dataclass(frozen=True, slots=True)
class DirectRelationDecision:
    operator: str
    left_clause_id: str
    right_clause_id: str
    evidence_clause_ids: tuple[str, ...]
    confidence: float = 0.0


@dataclass(frozen=True, slots=True)
class DocumentWindow:
    window_id: str
    clause_ids: tuple[str, ...]
    wordpiece_estimate: int
    semantic_hash: str


@dataclass(frozen=True, slots=True)
class DocumentCompilation:
    source_id: str
    source_hash: str
    exact_text: str
    clauses: tuple[ClauseOccurrence, ...]
    windows: tuple[DocumentWindow, ...]
    records: tuple[CompiledRecord, ...]
    relations: tuple[CompiledRelation, ...]
    opaque_clauses: tuple[str, ...]
    unresolved_mentions: tuple[str, ...]
    disposition: str
    failures: tuple[str, ...]
    transaction_hash: str
    model_profile: str
    model_calls: int
    trace: tuple[StageTrace, ...] = field(default_factory=tuple)
    verifier_decisions: tuple[VerifierDecision, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class RequestCompilation:
    request_hash: str
    exact_text: str
    question_clause_ids: tuple[str, ...]
    request_assumption_clause_ids: tuple[str, ...]
    explicit_scope_and_time: tuple[tuple[str, str], ...]
    route_terms: tuple[str, ...]
    policy_source: str | None
    disposition: str
    failures: tuple[str, ...] = ()
    factual_operations: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class DocumentTransaction:
    transaction_id: str
    tenant_id: str
    reality_id: str
    source_id: str
    source_hash: str
    base_generation_hash: str | None
    compilation_hash: str
    window_hashes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MinimapCell:
    cell_id: str
    level: int
    parent_id: str | None
    child_ids: tuple[str, ...]
    member_ids: tuple[str, ...]
    lexical_terms: tuple[str, ...]
    summary_hash: str


@dataclass(frozen=True, slots=True)
class CoverageCertificate:
    generation_hash: str
    request_hash: str
    selected_mumbrane_ids: tuple[str, ...]
    minimap_cell_ids: tuple[str, ...]
    boundary_relation_ids: tuple[str, ...]
    complete: bool
    certificate_hash: str


@dataclass(frozen=True, slots=True)
class RegionBinding:
    mumbrane_id: str
    tenant_id: str
    reality_id: str
    scope_key: str
    valid_from: int | None
    valid_to: int | None
