from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class SignedLiteral:
    atom_id: str
    polarity: int

    def __post_init__(self) -> None:
        if self.polarity not in (-1, 1):
            raise ValueError("POLARITY_INVALID")


@dataclass(frozen=True, slots=True)
class Atom:
    atom_id: str
    expression: str
    sort: str = "Prop"


@dataclass(frozen=True, slots=True)
class L9Factor:
    body_id: str
    input_literals: tuple[SignedLiteral, ...]
    outcome_literal: SignedLiteral
    source_key: str
    source_class: str
    authority: float = 1.0
    confidence: float = 1.0
    base_weight: float = 1.0
    scope_key: str = "global"
    reality_key: str = "standard"
    valid_from: int | None = None
    valid_to: int | None = None

    @property
    def weight(self) -> float:
        return self.authority * self.confidence * self.base_weight


@dataclass(frozen=True, slots=True)
class PolicyInstruction:
    opcode: str
    value: Any


@dataclass(frozen=True, slots=True)
class CompiledReasoningPolicy:
    policy_id: str
    revision: str
    instructions: tuple[PolicyInstruction, ...]
    source_text_hash: str
    policy_hash: str


@dataclass(frozen=True, slots=True)
class Prompt:
    query_id: str
    reality_key: str
    scope_key: str
    valid_at: int | None
    assumptions: tuple[SignedLiteral, ...]
    query_expression: str
    query_sort: str = "Prop"


@dataclass(frozen=True, slots=True)
class AtomState:
    atom_id: str
    positive: float
    negative: float
    tension: float


@dataclass(frozen=True, slots=True)
class CandidateState:
    literal: SignedLiteral
    activation: float
    opposing_activation: float
    margin: float
    supporting_body_ids: tuple[str, ...]
    opposing_body_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EquilibriumStep:
    sweep: int
    objective: float
    residual: float
    state_hash: str


@dataclass(frozen=True, slots=True)
class L9Result:
    disposition: str
    selected_literal: SignedLiteral | None
    candidates: tuple[CandidateState, ...]
    atom_states: tuple[AtomState, ...]
    factor_activations: tuple[tuple[str, float], ...]
    supporting_body_ids: tuple[str, ...]
    opposing_body_ids: tuple[str, ...]
    trajectory: tuple[EquilibriumStep, ...]
    objective: float
    residual: float
    policy_hash: str
    factual_operations: tuple[()] = ()
