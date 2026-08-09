from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from typing import Any


def canonical(value: Any) -> str:
    return json.dumps(
        asdict(value) if is_dataclass(value) else value,
        default=lambda item: asdict(item) if is_dataclass(item) else str(item),
        sort_keys=True,
        separators=(",", ":"),
    )


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class BenchmarkKnowledgeBody:
    body_id: str
    family: str
    operation: str
    revision: str = "l10-1-v1"

    @property
    def semantic_hash(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class PolicyInstruction:
    opcode: str


@dataclass(frozen=True, slots=True)
class CompiledBenchmarkPolicy:
    policy_id: str
    family: str
    instructions: tuple[PolicyInstruction, ...]
    knowledge_manifest_hash: str
    policy_hash: str
    factual_operations: tuple[()] = ()


@dataclass(frozen=True, slots=True)
class BenchmarkQuestion:
    question_id: str
    family: str
    raw_text: str
    answer_choices: tuple[str, ...]
    knowledge_manifest_hash: str
    policy_hash: str | None = None


@dataclass(frozen=True, slots=True)
class CategoricalAtomState:
    atom_id: str
    domain: tuple[str, ...]
    activations: tuple[float, ...]
    unknown_activation: float


@dataclass(frozen=True, slots=True)
class FactorState:
    factor_id: str
    compatibility: float
    energy: float


@dataclass(frozen=True, slots=True)
class GlobalEnergyState:
    atom_states: tuple[CategoricalAtomState, ...]
    factor_states: tuple[FactorState, ...]
    candidate_activations: tuple[tuple[str, float], ...]
    objective: float
    residual: float
    state_hash: str


@dataclass(frozen=True, slots=True)
class EquilibriumStep:
    iteration: int
    objective: float
    residual: float
    step_size: float
    state_hash: str


@dataclass(frozen=True, slots=True)
class BenchmarkCertificate:
    mode_ids: tuple[str, ...]
    policy_hash: str
    certificate_hash: str


@dataclass(frozen=True, slots=True)
class BenchmarkEquilibriumResult:
    question_id: str
    disposition: str
    selected_choice: str | None
    alternatives: tuple[str, ...]
    state: GlobalEnergyState
    trajectory: tuple[EquilibriumStep, ...]
    certificate: BenchmarkCertificate | None
    failure_codes: tuple[str, ...] = ()
    factual_operations: tuple[()] = ()
