"""Immutable public records for the elementwise compiler."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Anchor:
    element_id: str
    value: str
    kind: str
    source_start: int
    source_end: int


@dataclass(frozen=True, slots=True)
class Relation:
    operator: str
    ports: tuple[tuple[str, str], ...]
    source_start: int
    source_end: int
    polarity: str = "positive"
    modality: str = "asserted"
    quoted: bool = False


@dataclass(frozen=True, slots=True)
class RawCase:
    case_id: str
    text: str
    anchors: tuple[Anchor, ...]
    relations: tuple[Relation, ...]
    disposition: str
    family: str
    region: tuple[str, str, str, str, int | None] = ("tenant", "reality", "", "global", None)


@dataclass(frozen=True, slots=True)
class ElementProposal:
    element_id: str
    band: str
    value: str
    source_start: int
    source_end: int
    confidence: float
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Compilation:
    case_id: str
    disposition: str
    anchors: tuple[Anchor, ...]
    relations: tuple[Relation, ...]
    elements: tuple[ElementProposal, ...]
    failures: tuple[str, ...]
    semantic_hash: str
    encoder_forwards: int
    verifier_ok: bool
