from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Anchor:
    element_id: str
    value: str
    kind: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Relation:
    operator: str
    ports: tuple[tuple[str, str], ...]
    start: int
    end: int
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


@dataclass(frozen=True, slots=True)
class ElementProposal:
    band: str
    value: str
    start: int
    end: int
    confidence: float
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Compilation:
    case_id: str
    disposition: str
    anchors: tuple[Anchor, ...]
    relations: tuple[Relation, ...]
    proposals: tuple[ElementProposal, ...]
    failures: tuple[str, ...]
    semantic_hash: str
    encoder_forwards: int
    verifier_ok: bool
