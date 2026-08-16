from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_default)


def _default(value: object):
    if hasattr(value, "__dataclass_fields__"):
        return {name: getattr(value, name) for name in value.__dataclass_fields__}
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(type(value).__name__)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Atom:
    atom_id: str
    predicate: str
    arguments: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Factor:
    factor_id: str
    operator: str
    inputs: tuple[tuple[str, int], ...]
    outcome: tuple[str, int]
    source_class: str = "primary"
    weight: float = 1.0


@dataclass(frozen=True, slots=True)
class Clamp:
    atom_id: str
    polarity: int
    source_class: str = "primary"

    def __post_init__(self):
        if self.polarity not in (-1, 1):
            raise ValueError("invalid clamp polarity")


@dataclass(frozen=True, slots=True)
class Field:
    atoms: tuple[Atom, ...]
    factors: tuple[Factor, ...]
    clamps: tuple[Clamp, ...] = ()
    field_hash: str = ""

    def __post_init__(self):
        if not self.field_hash:
            object.__setattr__(self, "field_hash", digest((self.atoms, self.factors, self.clamps)))


@dataclass(frozen=True, slots=True)
class Query:
    query_id: str
    target: str
    polarity: int
    assumptions: tuple[tuple[str, int], ...] = ()
    policy: tuple[tuple[str, str], ...] = ()
    candidate_targets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BacktrackingAttempt:
    step_size: float
    objective: float
    accepted: bool


@dataclass(frozen=True, slots=True)
class Step:
    iteration: int
    objective: float
    residual: float
    state_delta: float
    factor_delta: float
    step_size: float
    attempts: tuple[BacktrackingAttempt, ...]
    state_hash: str


@dataclass(frozen=True, slots=True)
class Result:
    disposition: str
    selected: str | None
    atom_states: tuple[tuple[str, float, float], ...]
    factor_states: tuple[tuple[str, float], ...]
    trajectory: tuple[Step, ...]
    objective: float
    residual: float
    support: tuple[str, ...]
    signed_support: tuple[tuple[str, int], ...]
    field_hash_before: str
    field_hash_after: str
    policy_hash: str
    certificate_hash: str
