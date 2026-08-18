"""Immutable public contracts for the Moth runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class MothRoot:
    revision: str
    tenant_id: str
    reality_id: str
    model_manifest_sha256: str
    parasite_root_file_sha256: str
    numeric_profile_sha256: str
    default_dimensions: tuple[str, ...]
    source_authority: tuple[tuple[str, float], ...]
    limits: tuple[tuple[str, int], ...]
    renderer: tuple[tuple[str, Any], ...]
    root_sha256: str


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    source_id: str
    tier: Literal["primary", "weight", "secondary"]
    scope_id: str
    independent_source_key: str
    source_sha256: str
    text: str
    authority: float
    reality_id: str = "standard"
    valid_from: int | None = None
    valid_to: int | None = None
    session_id: str | None = None


@dataclass(frozen=True, slots=True)
class SourceRecord:
    source_id: str
    artifact_sha256: str
    generation_sha256: str
    active: bool


@dataclass(frozen=True, slots=True)
class SentenceAnchor:
    sentence_id: str
    source_id: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    text: str
    token_start: int
    token_end: int
    executable: bool
    opaque_reason: str | None = None


@dataclass(frozen=True, slots=True)
class TokenAnchor:
    token_anchor_id: str
    sentence_id: str
    token_id: int
    token_text: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    absolute_position: int
    owner_window: int
    owner_position: int
    overlap: bool
    vector_row: int


@dataclass(frozen=True, slots=True)
class CompiledSourceArtifact:
    artifact_sha256: str
    source: SourceEnvelope
    compiler_root_sha256: str
    sentences: tuple[SentenceAnchor, ...]
    tokens: tuple[TokenAnchor, ...]
    vector_blob_sha256: str
    vector_rows: int
    vector_width: int


@dataclass(frozen=True, slots=True)
class TokenFieldGeneration:
    generation_sha256: str
    parent_sha256: str | None
    root_sha256: str
    active_sources: tuple[tuple[str, str], ...]
    tombstoned_source_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SessionTurn:
    turn_sha256: str
    session_id: str
    text: str
    artifact_sha256: str | None
    compiled: bool
    created_ns: int


@dataclass(frozen=True, slots=True)
class SessionOverlayGeneration:
    overlay_sha256: str
    parent_sha256: str | None
    session_id: str
    active_turns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PredicateContract:
    predicate: str
    parameters: tuple[str, ...]
    slots: tuple[tuple[str, str], ...]
    constructions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IncompatibilityContract:
    left_predicate: str
    right_predicate: str


@dataclass(frozen=True, slots=True)
class RuleContract:
    rule_id: str
    premises: tuple[str, ...]
    outcome: str
    weight: float


@dataclass(frozen=True, slots=True)
class AggregateContract:
    aggregate_id: str
    declaration_predicate: str
    status_predicates: tuple[str, ...]
    outcome: str


@dataclass(frozen=True, slots=True)
class QuestionContract:
    intent: str
    constructions: tuple[str, ...]
    target_parameter: str


@dataclass(frozen=True, slots=True)
class DimensionProgram:
    dimension_id: str
    revision: str
    parameters: tuple[tuple[str, str], ...]
    predicates: tuple[PredicateContract, ...]
    incompatibilities: tuple[IncompatibilityContract, ...]
    rules: tuple[RuleContract, ...]
    aggregates: tuple[AggregateContract, ...]
    questions: tuple[QuestionContract, ...]
    decision_weights: tuple[tuple[str, float], ...]
    dimension_sha256: str


@dataclass(frozen=True, slots=True)
class ObjectBinding:
    serial: str
    object_type: str
    surface: str
    source_id: str
    sentence_id: str
    char_start: int
    char_end: int


@dataclass(frozen=True, slots=True)
class PredicateHypothesis:
    hypothesis_id: str
    predicate: str
    arguments: tuple[str, ...]
    polarity: int
    source_id: str
    sentence_id: str
    char_start: int
    char_end: int
    confidence: float
    independent_source_key: str
    authority: float
    accepted: bool = True
    rejection_reason: str | None = None


@dataclass(frozen=True, slots=True)
class GroundedRule:
    rule_id: str
    premises: tuple[str, ...]
    outcome: str
    weight: float
    kind: str


@dataclass(frozen=True, slots=True)
class GroundedProgram:
    program_sha256: str
    request_id: str
    target_serial: str
    target_surface: str
    dimension_ids: tuple[str, ...]
    predicates: tuple[PredicateHypothesis, ...]
    rejected: tuple[PredicateHypothesis, ...]
    derived_atoms: tuple[str, ...]
    rules: tuple[GroundedRule, ...]
    conflicts: tuple[str, ...]
    decision_support: tuple[tuple[str, float, tuple[str, ...]], ...]
    source_inventory_sha256: str


@dataclass(frozen=True, slots=True)
class MothRequest:
    request_sha256: str
    request_id: str
    session_id: str
    question: str
    persistent_generation_sha256: str
    overlay_generation_sha256: str | None
    dimension_hashes: tuple[str, ...]
    scope_id: str


@dataclass(frozen=True, slots=True)
class LatentStateView:
    disposition: str
    selected: str | None
    candidates: tuple[tuple[str, float, float, float, bool], ...]
    decisive_factor_ids: tuple[str, ...]
    certificate_sha256: str


@dataclass(frozen=True, slots=True)
class RendererProposal:
    text: str
    claim_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RendererAudit:
    audit_sha256: str
    provider: str
    attempted: bool
    accepted: bool
    diagnostic: str | None
    proposal: RendererProposal | None


@dataclass(frozen=True, slots=True)
class MothResult:
    result_sha256: str
    authorization_sha256: str
    request_sha256: str
    program_sha256: str
    field_sha256: str
    bea_request_sha256: str
    certificate_sha256: str
    disposition: str
    selected: str | None
    target: str
    claims: tuple[tuple[str, str], ...]
    evidence: tuple[tuple[str, str, str], ...]
    lineage: tuple[str, ...]
    candidates: tuple[tuple[str, float, float, float, bool], ...]
    response_text: str
    renderer: str
    diagnostics: tuple[str, ...] = ()
    active_dimensions: tuple[str, ...] = ()
    bound_parameters: tuple[tuple[str, str], ...] = ()
    hashes: tuple[tuple[str, str], ...] = ()
    metadata: tuple[tuple[str, Any], ...] = field(default_factory=tuple)
