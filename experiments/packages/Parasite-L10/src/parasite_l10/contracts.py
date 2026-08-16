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
        ensure_ascii=True,
    )


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class BenchmarkKnowledgeBody:
    body_id: str
    family: str
    revision: str
    input_types: tuple[str, ...]
    output_type: str
    operation: str
    parameters: tuple[tuple[str, object], ...] = ()
    source_key: str = "l10-generic-knowledge"

    @property
    def semantic_hash(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class PolicyInstruction:
    opcode: str
    value: str = "true"


@dataclass(frozen=True, slots=True)
class CompiledBenchmarkPolicy:
    policy_id: str
    family: str
    revision: str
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
    policy_hash: str | None


@dataclass(frozen=True, slots=True)
class TaskAtom:
    atom_id: str
    label: str


@dataclass(frozen=True, slots=True)
class TaskFactor:
    factor_id: str
    inputs: tuple[str, ...]
    outcome: str
    operation: str
    payload: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class CompilerEvent:
    stage: str
    detail: str


@dataclass(frozen=True, slots=True)
class CompiledTaskGraph:
    question_id: str
    family: str
    atoms: tuple[TaskAtom, ...]
    factors: tuple[TaskFactor, ...]
    prompt_clamps: tuple[str, ...]
    candidate_atoms: tuple[str, ...]
    compiler_trace: tuple[CompilerEvent, ...]
    graph_hash: str


@dataclass(frozen=True, slots=True)
class EquilibriumStep:
    sweep: int
    objective: float
    residual: float
    state_hash: str


@dataclass(frozen=True, slots=True)
class BenchmarkCertificate:
    supporting_factor_ids: tuple[str, ...]
    policy_hash: str
    certificate_hash: str


@dataclass(frozen=True, slots=True)
class BenchmarkEquilibriumResult:
    question_id: str
    disposition: str
    selected_choice: str | None
    alternatives: tuple[str, ...]
    atom_states: tuple[tuple[str, float], ...]
    factor_activations: tuple[tuple[str, float], ...]
    trajectory: tuple[EquilibriumStep, ...]
    certificate: BenchmarkCertificate | None
    objective: float
    residual: float
    factual_operations: tuple[()] = ()
