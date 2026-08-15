"""Bounded projected optimization over a complete vector Mumbrane field."""

from __future__ import annotations

from itertools import pairwise

import numpy as np

from .contracts import (
    FlowProblem,
    OptimizationResult,
    OptimizationStep,
    PromptBoundary,
    RequestField,
    RootProgram,
)
from .field import LoadedMumbrane


def project_simplex(values: np.ndarray) -> np.ndarray:
    vector = np.asarray(values, dtype=np.float64)
    ordered = np.sort(vector)[::-1]
    cumulative = np.cumsum(ordered) - 1.0
    indexes = np.nonzero(
        ordered - cumulative / np.arange(1, len(vector) + 1) > 0
    )[0]
    theta = cumulative[indexes[-1]] / float(indexes[-1] + 1)
    return np.maximum(vector - theta, 0.0)


def _normalize(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    norm = np.linalg.norm(array, axis=-1, keepdims=True)
    return array / np.maximum(norm, 1e-12)


def _maximum_cosine(left: np.ndarray, right: np.ndarray) -> float:
    if not len(left) or not len(right):
        return 0.0
    return float(np.max(_normalize(left) @ _normalize(right).T))


def identity_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    scores = [
        float((_normalize(source.outbound[left:left + 1]) @ _normalize(target.inbound[right:right + 1]).T)[0, 0])
        for left, outbound_key in enumerate(source.outbound_identity_keys)
        for right, inbound_key in enumerate(target.inbound_identity_keys)
        if outbound_key == inbound_key
    ]
    return max(scores, default=0.0)


def _prompt_identity_relevance(
    rows: tuple, item: LoadedMumbrane, direction: str, fallback: np.ndarray
) -> float:
    selected = tuple(row for row in rows if row.kind == direction)
    keyed = tuple(row for row in selected if row.identity_key is not None)
    band = item.inbound if direction == "start" else item.outbound
    keys = item.inbound_identity_keys if direction == "start" else item.outbound_identity_keys
    if any(row.identity_key == "*" for row in keyed):
        return float(bool(len(band)))
    if keyed:
        scores = [
            float((_normalize(np.asarray(row.vector)[None, :]) @ _normalize(band[index:index + 1]).T)[0, 0])
            for row in keyed for index, key in enumerate(keys) if row.identity_key == key
        ]
        return max(scores, default=0.0)
    return _maximum_cosine(fallback, band if len(band) else item.content[None, :])


def _visible_for_prompt(
    root: RootProgram, prompt: PromptBoundary, item: LoadedMumbrane
) -> bool:
    if not item.directional_evidence_eligible or item.confidence < root.semantic_confidence_threshold:
        return False
    if item.scope_id not in {"global", prompt.scope_id}:
        return False
    if prompt.requested_time is None:
        return item.valid_from is None and item.valid_to is None
    return (
        (item.valid_from is None or item.valid_from <= prompt.requested_time)
        and (item.valid_to is None or prompt.requested_time <= item.valid_to)
    )


def build_problem(
    root: RootProgram,
    prompt: PromptBoundary,
    mumbranes: tuple[LoadedMumbrane, ...],
    start_vectors: np.ndarray,
    goal_vectors: np.ndarray,
    request_field: RequestField | None = None,
) -> FlowProblem:
    if request_field is not None:
        if request_field.generation_sha256 == "" or any(row.authority != 0.0 for row in request_field.prompt_mumbranes):
            raise ValueError("REQUEST_FIELD_INVALID")
        if tuple(sorted(item.mumbrane_id for item in mumbranes)) != tuple(sorted(request_field.evidence_mumbrane_ids)):
            raise ValueError("REQUEST_FIELD_MEMBERSHIP_INVALID")
    eligible = tuple(sorted(
        (item for item in mumbranes if _visible_for_prompt(root, prompt, item)),
        key=lambda item: item.mumbrane_id,
    ))
    if not eligible:
        raise ValueError("FIELD_HAS_NO_DIRECTIONAL_EVIDENCE")
    if len(eligible) > root.field_limit:
        raise ValueError("FIELD_LIMIT_EXCEEDED")
    if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13"} and request_field is not None:
        start = np.array([_prompt_identity_relevance(
            request_field.prompt_mumbranes, item, "start", start_vectors,
        ) for item in eligible])
        goal = np.array([_prompt_identity_relevance(
            request_field.prompt_mumbranes, item, "goal", goal_vectors,
        ) for item in eligible])
    else:
        start = np.array([
            _maximum_cosine(start_vectors, item.inbound if len(item.inbound) else item.content[None, :])
            for item in eligible
        ])
        goal = np.array([
            _maximum_cosine(goal_vectors, item.outbound if len(item.outbound) else item.content[None, :])
            for item in eligible
        ])
    matrix = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
    for left, source in enumerate(eligible):
        for right, target in enumerate(eligible):
            score = (
                identity_compatibility(source, target)
                if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13"}
                else _maximum_cosine(source.outbound, target.inbound)
            )
            if left == right:
                score = 0.0
            elif source.source_id == target.source_id and not root.revision.endswith(("-7", "-13")):
                score *= 0.5
            if (
                source.context.size
                and target.context.size
                and _maximum_cosine(source.context, target.context)
                < root.energy_value("compatibility_floor")
            ):
                score = 0.0
            if source.polarity != target.polarity and float(
                source.content @ target.content
            ) >= 0.9:
                score = 0.0
            score *= (source.authority * target.authority) ** 0.5
            score *= (source.confidence * target.confidence) ** 0.5
            matrix[left, right] = score
    compatibility_floor = root.energy_value("compatibility_floor")
    relevance_floor = root.energy_value("relevance_floor")
    matrix = np.where(
        matrix >= compatibility_floor,
        np.clip((matrix - compatibility_floor) / (1.0 - compatibility_floor), 0.0, 1.0),
        -root.energy_value("incompatibility_penalty"),
    )
    start = np.clip((start - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0)
    goal = np.clip((goal - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0)
    return FlowProblem(
        prompt.request_id, tuple(item.mumbrane_id for item in eligible), start, goal, matrix,
        root.maximum_depth, root.energy_value("prompt_weight"),
        root.energy_value("compatibility_weight"), root.energy_value("length_cost"),
    )


def path_energy(problem: FlowProblem, path: tuple[int, ...]) -> float:
    value = problem.length_cost * len(path)
    value -= problem.prompt_weight * float(problem.start_relevance[path[0]])
    value -= problem.prompt_weight * float(problem.goal_relevance[path[-1]])
    value -= problem.compatibility_weight * sum(
        float(problem.compatibility[left, right]) for left, right in pairwise(path)
    )
    return float(value)


def relaxed_energy(problem: FlowProblem, activations: np.ndarray) -> float:
    value = problem.length_cost * activations.shape[0]
    value -= problem.prompt_weight * float(activations[0] @ problem.start_relevance)
    value -= problem.prompt_weight * float(activations[-1] @ problem.goal_relevance)
    for left, right in pairwise(activations):
        value -= problem.compatibility_weight * float(left @ problem.compatibility @ right)
    return float(value)


def gradient(problem: FlowProblem, activations: np.ndarray) -> np.ndarray:
    result = np.zeros_like(activations)
    result[0] -= problem.prompt_weight * problem.start_relevance
    result[-1] -= problem.prompt_weight * problem.goal_relevance
    for phase in range(len(activations) - 1):
        result[phase] -= problem.compatibility_weight * (
            problem.compatibility @ activations[phase + 1]
        )
        result[phase + 1] -= problem.compatibility_weight * (
            problem.compatibility.T @ activations[phase]
        )
    return result


def finite_difference(
    problem: FlowProblem, activations: np.ndarray, delta: float = 1e-6
) -> np.ndarray:
    result = np.zeros_like(activations)
    for phase in range(activations.shape[0]):
        for item in range(activations.shape[1]):
            plus = activations.copy()
            minus = activations.copy()
            plus[phase, item] += delta
            minus[phase, item] -= delta
            result[phase, item] = (
                relaxed_energy(problem, plus) - relaxed_energy(problem, minus)
            ) / (2 * delta)
    return result


def _initial(problem: FlowProblem, depth: int, restart: int) -> np.ndarray:
    size = len(problem.mumbrane_ids)
    values = np.full((depth, size), 1.0 / size, dtype=np.float64)
    if restart == 1:
        values[0] = project_simplex(problem.start_relevance)
        values[-1] = project_simplex(problem.goal_relevance)
    elif restart == 2:
        values[0] = project_simplex(problem.start_relevance)
        for phase in range(1, depth):
            values[phase] = project_simplex(problem.compatibility.T @ values[phase - 1])
    elif restart == 3:
        values[-1] = project_simplex(problem.goal_relevance)
        for phase in range(depth - 2, -1, -1):
            values[phase] = project_simplex(problem.compatibility @ values[phase + 1])
    return values


def optimize(problem: FlowProblem, root: RootProgram) -> OptimizationResult:
    settings = dict(root.optimizer)
    candidates: list[tuple[float, tuple[int, ...], np.ndarray]] = []
    trace: list[OptimizationStep] = []
    for depth in range(1, problem.maximum_depth + 1):
        for restart in range(int(settings["restarts"])):
            values = _initial(problem, depth, restart)
            for step in range(1, int(settings["maximum_steps"]) + 1):
                current = relaxed_energy(problem, values)
                direction = gradient(problem, values)
                rate = float(settings["learning_rate"])
                accepted = False
                for _ in range(int(settings["backtracking_retries"])):
                    proposed = np.stack([
                        project_simplex(row - rate * derivative)
                        for row, derivative in zip(values, direction, strict=True)
                    ])
                    energy = relaxed_energy(problem, proposed)
                    change = float(np.linalg.norm(proposed - values))
                    if energy <= current + float(settings["accepted_energy_tolerance"]):
                        values = proposed
                        trace.append(OptimizationStep(
                            depth, restart, step, energy, change, True, rate,
                        ))
                        accepted = True
                        break
                    trace.append(OptimizationStep(
                        depth, restart, step, energy, change, False, rate,
                    ))
                    rate *= 0.5
                if not accepted or change <= float(settings["convergence_tolerance"]):
                    break
            path = tuple(int(np.argmax(row)) for row in values)
            candidates.append((path_energy(problem, path), path, values.copy()))
    candidates.sort(key=lambda item: (
        item[0], tuple(problem.mumbrane_ids[index] for index in item[1]),
    ))
    energy, path, values = candidates[0]
    alternatives = [item[0] for item in candidates[1:] if item[1] != path]
    margin = min(alternatives, default=float("inf")) - energy
    repeated = len(set(path)) != len(path)
    accepted = margin >= root.energy_value("acceptance_margin") and not repeated
    failures = ("UNSUPPORTED_CYCLE",) if repeated else ()
    flows = tuple(
        tuple(tuple(float(value) for value in row) for row in np.outer(left, right))
        for left, right in pairwise(values)
    )
    return OptimizationResult(
        "candidate" if accepted else "abstain", path if accepted else (),
        tuple(tuple(float(value) for value in row) for row in values),
        flows, energy, float(margin), tuple(trace), failures,
    )
