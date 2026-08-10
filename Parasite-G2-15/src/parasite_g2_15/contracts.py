"""Small immutable contracts for the G2.15 experiment."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Anchor:
    anchor_id: str
    text: str
    kind: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Relation:
    relation_type: str
    arguments: tuple[tuple[str, str], ...]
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
class Compilation:
    case_id: str
    disposition: str
    anchors: tuple[Anchor, ...]
    relations: tuple[Relation, ...]
    failures: tuple[str, ...]
    semantic_hash: str
    encoder_forwards: int
    verifier_ok: bool
