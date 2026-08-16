"""Immutable, source-backed contracts for the v0.5.2 Python reality build."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Evidence:
    text: str
    occurrence: int


@dataclass(frozen=True, slots=True)
class ProposalElement:
    """Untrusted M3 output.  Offsets, IDs, weights, and regions are absent by design."""

    kind: str
    text: str
    occurrence: int
    key: str = ""
    predicate: str = ""
    arguments: tuple[str, ...] = ()
    polarity: int = 1
    modality: str = "asserted"
    context: str = ""
    operator: str = ""
    inputs: tuple[str, ...] = ()
    outcome: str = ""
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True, slots=True)
class SourceOccurrence:
    occurrence_id: str
    source_id: str
    text: str
    character_start: int
    character_end: int
    byte_start: int
    byte_end: int
    source_hash: str


@dataclass(frozen=True, slots=True)
class SemanticCompilationGroup:
    group_id: str
    source_id: str
    source_hash: str
    source_occurrences: tuple[SourceOccurrence, ...]
    entities: tuple[ProposalElement, ...]
    atoms: tuple[ProposalElement, ...]
    factors: tuple[ProposalElement, ...]
    opaque_occurrences: tuple[SourceOccurrence, ...]
    transaction_hash: str


@dataclass(frozen=True, slots=True)
class SemanticTransaction:
    source_id: str
    source_hash: str
    groups: tuple[SemanticCompilationGroup, ...]
    transaction_hash: str


@dataclass(frozen=True, slots=True)
class CompiledQuery:
    predicate: str
    arguments: tuple[str, ...]
    polarity: int
    query_hash: str


@dataclass(frozen=True, slots=True)
class CompiledPolicy:
    opcodes: tuple[tuple[str, str], ...]
    binding_hash: str


@dataclass(frozen=True, slots=True)
class RequestTopologyOverlay:
    """Verified executable topology that exists only for one request."""

    request_hash: str
    generation_hash: str
    selected_occurrence_ids: tuple[str, ...]
    atoms: tuple[object, ...]
    clamps: tuple[object, ...]
    factors: tuple[object, ...]
    policy: tuple[tuple[str, str], ...]
    evidence_hash: str
    overlay_hash: str
