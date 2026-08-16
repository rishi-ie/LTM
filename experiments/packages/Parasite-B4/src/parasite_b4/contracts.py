from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any


def hash_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True, order=True)
class Literal:
    predicate: str
    arguments: tuple[str, ...] = ()
    polarity: bool = True

    def key(self) -> str:
        sign = "" if self.polarity else "not "
        return sign + self.predicate + "(" + ",".join(self.arguments) + ")"

    def opposite(self) -> Literal:
        return Literal(self.predicate, self.arguments, not self.polarity)


@dataclass(frozen=True)
class Factor:
    body_id: str
    inputs: tuple[Literal, ...]
    outcome: Literal
    source_key: str = "generated"
    rule_kind: str = "implication"


@dataclass(frozen=True)
class FolioReality:
    reality_id: str
    premise_literals: tuple[Literal, ...]
    factors: tuple[Factor, ...]
    source_hash: str
    mumbrane_count: int
    generation_hash: str


@dataclass(frozen=True)
class FolioQuery:
    query_id: str
    reality_id: str
    literal: Literal
    source_hash: str


@dataclass(frozen=True)
class ProofStep:
    body_id: str
    outcome: Literal
    inputs: tuple[Literal, ...]
    sweep: int


@dataclass(frozen=True)
class FolioEquilibriumResult:
    query_id: str
    disposition: str
    selected_label: str | None
    positive_activation: float
    negative_activation: float
    objective: float
    residual: float
    sweeps: int
    state_hash: str
    reality_hash: str
    certificate: tuple[ProofStep, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
