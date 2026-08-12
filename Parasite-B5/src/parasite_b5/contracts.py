from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass


def digest(value: object) -> str:
    def encode(item: object) -> object:
        if is_dataclass(item) and not isinstance(item, type):
            return asdict(item)
        if isinstance(item, (set, frozenset)):
            return sorted(item)
        if isinstance(item, tuple):
            return list(item)
        raise TypeError(f"UNHASHABLE_EVIDENCE_TYPE:{type(item).__name__}")

    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=encode)
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class BookMumbrane:
    mumbrane_id: str
    section_id: str
    text: str
    kind: str
    source_id: str


@dataclass(frozen=True, slots=True)
class BookFactor:
    factor_id: str
    section_id: str
    premise_ids: tuple[str, ...]
    outcome_id: str
    outcome_polarity: int
    premise_polarities: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not self.premise_ids or self.outcome_polarity not in {-1, 1}:
            raise ValueError("B5_FACTOR_POLARITY_INVALID")
        if self.premise_polarities and (
            len(self.premise_polarities) != len(self.premise_ids)
            or any(value not in {-1, 1} for value in self.premise_polarities)
        ):
            raise ValueError("B5_PREMISE_POLARITY_INVALID")


@dataclass(frozen=True, slots=True)
class BookField:
    mumbranes: tuple[BookMumbrane, ...]
    factors: tuple[BookFactor, ...]
    positive_clamps: tuple[str, ...]
    negative_clamps: tuple[str, ...]
    field_hash: str
    tenant_id: str = "b5"
    reality_id: str = "textbook"


@dataclass(frozen=True, slots=True)
class BookQuestion:
    question_id: str
    target_id: str
    category: str
    expected: str
    expected_depth: int
    tenant_id: str = "b5"
    reality_id: str = "textbook"


@dataclass(frozen=True, slots=True)
class Frontier:
    mumbrane_ids: tuple[str, ...]
    factor_ids: tuple[str, ...]
    complete: bool
    certificate_hash: str


@dataclass(frozen=True, slots=True)
class BookResult:
    question_id: str
    disposition: str
    positive_ids: tuple[str, ...]
    negative_ids: tuple[str, ...]
    factor_ids: tuple[str, ...]
    sweeps: int
    field_hash: str
    frontier_hash: str
    certificate_hash: str
