"""Exact public and evaluator-only records for VNM-0."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


def digest(value: object) -> str:
    return hashlib.sha256(repr(value).encode("utf-8")).hexdigest()


def _readonly(value: NDArray[np.floating], *, rows: bool = False) -> NDArray[np.float32]:
    result = np.asarray(value, dtype=np.float32).copy()
    if rows:
        norms = np.linalg.norm(result, axis=-1, keepdims=True)
        result /= np.maximum(norms, 1e-8)
    elif result.size:
        result /= max(float(np.linalg.norm(result)), 1e-8)
    if not np.isfinite(result).all():
        raise ValueError("NONFINITE_VECTOR")
    result.setflags(write=False)
    return result


@dataclass(frozen=True, slots=True)
class VectorMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    char_start: int
    char_end: int
    content: NDArray[np.float32]
    inbound: NDArray[np.float32]
    outbound: NDArray[np.float32]
    context: NDArray[np.float32]
    authority: float
    confidence: float
    semantic_hash: str

    def __post_init__(self) -> None:
        if len(self.source_sha256) != 64 or not 0 <= self.char_start < self.char_end:
            raise ValueError("INVALID_GROUNDING")
        if not 0.0 <= self.authority <= 1.0 or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("INVALID_WEIGHT")
        dimension = int(np.asarray(self.content).size)
        inbound = np.asarray(self.inbound)
        outbound = np.asarray(self.outbound)
        context = np.asarray(self.context)
        if inbound.ndim != 2 or outbound.ndim != 2 or context.ndim != 2:
            raise ValueError("INVALID_VECTOR_RANK")
        if inbound.shape[1] != dimension or outbound.shape[1] != dimension or context.shape[1] != dimension:
            raise ValueError("VECTOR_DIMENSION_MISMATCH")
        object.__setattr__(self, "content", _readonly(self.content))
        object.__setattr__(self, "inbound", _readonly(inbound, rows=True))
        object.__setattr__(self, "outbound", _readonly(outbound, rows=True))
        object.__setattr__(self, "context", _readonly(context, rows=True))


@dataclass(frozen=True, slots=True)
class FlowProblem:
    problem_id: str
    start_relevance: NDArray[np.float64]
    goal_relevance: NDArray[np.float64]
    compatibility: NDArray[np.float64]
    maximum_depth: int
    prompt_weight: float = 2.0
    compatibility_weight: float = 1.0
    length_cost: float = 0.15

    def __post_init__(self) -> None:
        start = np.asarray(self.start_relevance, dtype=np.float64)
        goal = np.asarray(self.goal_relevance, dtype=np.float64)
        compatibility = np.asarray(self.compatibility, dtype=np.float64)
        if start.ndim != 1 or goal.shape != start.shape or compatibility.shape != (len(start), len(start)):
            raise ValueError("INVALID_FLOW_SHAPE")
        if not 1 <= self.maximum_depth <= 4 or not np.isfinite(compatibility).all():
            raise ValueError("INVALID_FLOW_PROBLEM")
        object.__setattr__(self, "start_relevance", start)
        object.__setattr__(self, "goal_relevance", goal)
        object.__setattr__(self, "compatibility", compatibility)


@dataclass(frozen=True, slots=True)
class OptimizationStep:
    depth: int
    restart: int
    step: int
    energy: float
    residual: float
    accepted: bool
    learning_rate: float


@dataclass(frozen=True, slots=True)
class RuntimeResult:
    problem_id: str
    disposition: str
    selected_path: tuple[int, ...]
    phase_activations: tuple[tuple[float, ...], ...]
    transition_flows: tuple[tuple[tuple[float, ...], ...], ...]
    energy: float
    margin: float
    trace: tuple[OptimizationStep, ...]
    failure_codes: tuple[str, ...]
    factual_operations: tuple[()] = ()

    def __post_init__(self) -> None:
        if self.factual_operations:
            raise ValueError("FACTUAL_OPERATIONS_FORBIDDEN")


@dataclass(frozen=True, slots=True)
class OracleCertificate:
    problem_id: str
    optimum_path: tuple[int, ...]
    runner_up_path: tuple[int, ...]
    optimum_energy: float
    runner_up_energy: float
    margin: float
    certified_radius: float
    brute_force_agreement: bool | None


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    decision: str
    classification: str
    first_failed_gate: str | None
    gates: tuple[tuple[str, bool], ...]
    artifact_hashes: tuple[tuple[str, str], ...]
    next_action: str
