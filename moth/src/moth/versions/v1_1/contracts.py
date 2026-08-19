"""Immutable experiment contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class GRQDimension:
    revision: str
    dimension_id: str
    limits: tuple[tuple[str, int], ...]
    dimension_sha256: str


@dataclass(frozen=True, slots=True)
class PropositionRef:
    object_surface: str
    state_surface: str
    object_serial: str
    state_serial: str

    @property
    def key(self) -> tuple[str, str]:
        return self.object_serial, self.state_serial


@dataclass(frozen=True, slots=True)
class SignedFact:
    fact_id: str
    proposition: PropositionRef
    polarity: int
    source_id: str
    sentence_id: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    authority: float
    independent_source_key: str
    construction_id: str


@dataclass(frozen=True, slots=True)
class SignedRule:
    rule_id: str
    premises: tuple[tuple[PropositionRef, int], ...]
    consequent: PropositionRef
    consequent_polarity: int
    source_id: str
    sentence_id: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    authority: float
    independent_source_key: str
    construction_id: str


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    turn_index: int
    speaker: str
    text: str
    session_id: str
    turn_sha256: str


@dataclass(frozen=True, slots=True)
class ConversationCheckpoint:
    checkpoint_id: str
    after_turn: int
    question: str
    expected: str | None = None


@dataclass(frozen=True, slots=True)
class GroundedConversationProgram:
    program_sha256: str
    request_id: str
    session_id: str
    persistent_generation_sha256: str
    overlay_generation_sha256: str | None
    dimension_sha256: str
    target: PropositionRef
    facts: tuple[SignedFact, ...]
    rules: tuple[SignedRule, ...]
    rejected: tuple[tuple[str, str, str], ...]
    graph_depth: int
    source_inventory_sha256: str


@dataclass(frozen=True, slots=True)
class GRQRequest:
    request_sha256: str
    request_id: str
    session_id: str
    question: str
    program_sha256: str
    target: PropositionRef


@dataclass(frozen=True, slots=True)
class GRQProjectionCertificate:
    certificate_sha256: str
    verified: bool
    failure_codes: tuple[str, ...]
    reconstructed_program_sha256: str
    atom_count: int
    factor_count: int


@dataclass(frozen=True, slots=True)
class GRQAuthorization:
    authorization_sha256: str
    disposition: str
    target: PropositionRef
    claim_id: str
    evidence_ids: tuple[str, ...]
    lineage: tuple[str, ...]
    certificate_sha256: str


@dataclass(frozen=True, slots=True)
class GRQResult:
    result_sha256: str
    case_id: str
    checkpoint_id: str
    disposition: str
    target: PropositionRef
    positive: float
    negative: float
    tension: float
    program_sha256: str
    field_sha256: str
    request_sha256: str
    projection_certificate_sha256: str
    bea_certificate_sha256: str
    authorization_sha256: str
    evidence_ids: tuple[str, ...]
    lineage: tuple[str, ...]
    response_text: str
    hashes: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class GRQFreezeManifest:
    freeze_sha256: str
    payload: tuple[tuple[str, Any], ...]


@dataclass(frozen=True, slots=True)
class GRQPanelManifest:
    panel_sha256: str
    freeze_sha256: str
    evaluator_identity: str
    case_count: int
    control_count: int


@dataclass(frozen=True, slots=True)
class GRQReport:
    report_sha256: str
    classification: str
    passed: bool
    gate_rows: tuple[tuple[str, float], ...]
    counterexamples: tuple[dict[str, Any], ...]
