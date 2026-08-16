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
from .policy import project_reasoning_policies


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


def _semantic_relevance(vectors: np.ndarray, item: LoadedMumbrane) -> float:
    bands = [item.content[None, :], item.inbound, item.outbound, item.context]
    return max((_maximum_cosine(vectors, band) for band in bands if len(band)), default=0.0)


def _semantic_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    content = _maximum_cosine(source.content[None, :], target.content[None, :])
    if source.segment.text == target.segment.text:
        content = 0.0
    relational = max(
        identity_compatibility(source, target),
        _maximum_cosine(source.outbound, target.inbound),
    )
    return max(content, relational)


def identity_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    scores = [
        float((_normalize(source.outbound[left:left + 1]) @ _normalize(target.inbound[right:right + 1]).T)[0, 0])
        for left, outbound_key in enumerate(source.outbound_identity_keys)
        for right, inbound_key in enumerate(target.inbound_identity_keys)
        if outbound_key == inbound_key
    ]
    return max(scores, default=0.0)


_BIDIRECTIONAL = frozenset({"identity", "membership", "attribute", "authorship", "kinship", "location"})


def _v15_bands(item: LoadedMumbrane) -> tuple[tuple[np.ndarray, tuple[str, ...]], ...]:
    forward = ((item.inbound, item.inbound_identity_keys), (item.outbound, item.outbound_identity_keys))
    return (forward, ((item.outbound, item.outbound_identity_keys), (item.inbound, item.inbound_identity_keys))) if set(item.relation_families) & _BIDIRECTIONAL else (forward,)


def _v15_identity_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    scores = []
    for (_left_in, _), (left_out, left_keys) in _v15_bands(source):
        for (right_in, right_keys), _right_out in _v15_bands(target):
            for left, key in enumerate(left_keys):
                for right, other in enumerate(right_keys):
                    if key == other:
                        scores.append(float((_normalize(left_out[left:left + 1]) @ _normalize(right_in[right:right + 1]).T)[0, 0]))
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
    if (
        root.revision != "parasite-root/vector-native-18"
        and (not item.directional_evidence_eligible or item.confidence < root.semantic_confidence_threshold)
    ):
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
    cue_vectors: np.ndarray | None = None,
    context_vectors: np.ndarray | None = None,
    reasoning_policies: tuple = (),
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
    if root.revision == "parasite-root/vector-native-18":
        queries = context_vectors if context_vectors is not None and len(context_vectors) else np.vstack((start_vectors, goal_vectors))
        relevance = np.array([_semantic_relevance(queries, item) for item in eligible])
        matrix = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
        for left, source in enumerate(eligible):
            for right, target in enumerate(eligible):
                if left == right:
                    continue
                score = _semantic_compatibility(source, target)
                if source.polarity != target.polarity and float(source.content @ target.content) >= 0.9:
                    score = 0.0
                matrix[left, right] = score * (source.authority * target.authority) ** 0.5
        floor = root.energy_value("compatibility_floor")
        matrix = np.where(
            matrix >= floor,
            np.clip((matrix - floor) / (1.0 - floor), 0.0, 1.0),
            -root.energy_value("incompatibility_penalty"),
        )
        relevance_floor = root.energy_value("relevance_floor")
        relevance = np.clip(
            (relevance - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0,
        )
        policy = project_reasoning_policies(
            reasoning_policies, eligible, reality_id=root.reality_id, scope_id=prompt.scope_id,
        )
        return FlowProblem(
            prompt.request_id, tuple(item.mumbrane_id for item in eligible),
            np.zeros_like(relevance), np.zeros_like(relevance), matrix, root.maximum_depth,
            root.energy_value("prompt_weight"), root.energy_value("compatibility_weight"),
            root.energy_value("length_cost") * policy.length_factor,
            None, relevance * (
                root.energy_value("prompt_weight") / root.energy_value("compatibility_weight")
            ), policy.bias if policy.policy_ids else None,
            float(root.reasoning_value("policy_weight")) if policy.policy_ids else 0.0,
            policy.policy_ids, policy.policy_sha256 if policy.policy_ids else "", 0.0,
        )
    if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15"} and request_field is not None:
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
    if root.revision.endswith("-15") and request_field is not None:
        starts = {row.identity_key for row in request_field.prompt_mumbranes if row.kind == "start" and row.identity_key}
        goals = {row.identity_key for row in request_field.prompt_mumbranes if row.kind == "goal" and row.identity_key not in {"*"}}
        for index, item in enumerate(eligible):
            if set(item.relation_families) & _BIDIRECTIONAL:
                if starts & set(item.outbound_identity_keys):
                    start[index] = max(start[index], 1.0)
                if goals & set(item.inbound_identity_keys):
                    goal[index] = max(goal[index], 1.0)
    matrix = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
    for left, source in enumerate(eligible):
        for right, target in enumerate(eligible):
            score = (
                (_v15_identity_compatibility(source, target) if root.revision.endswith("-15") else identity_compatibility(source, target))
                if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15"}
                else _maximum_cosine(source.outbound, target.inbound)
            )
            if left == right:
                score = 0.0
            elif source.source_id == target.source_id and not root.revision.endswith(("-7", "-13", "-14", "-15", "-16", "-17")):
                score *= 0.5
            if (
                not root.revision.endswith(("-16", "-17"))
                and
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
    if root.revision in {"parasite-root/vector-native-14", "parasite-root/vector-native-15"} and prompt.goal_mode == "open":
        inbound_keys = {key for item in eligible for key in item.inbound_identity_keys}
        goal = np.array([
            _maximum_cosine(goal_vectors, item.outbound) if any(
                key not in inbound_keys for key in item.outbound_identity_keys
            ) else 0.0
            for item in eligible
        ])
    goal = np.clip((goal - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0)
    cues = None
    if root.revision.endswith("-15") and cue_vectors is not None and len(cue_vectors):
        cues = np.array([[
            _maximum_cosine(vector[None, :], item.context if len(item.context) else item.content[None, :])
            for item in eligible
        ] for vector in cue_vectors])
    context = None
    if root.revision.endswith(("-16", "-17")) and context_vectors is not None and len(context_vectors):
        context = np.array([
            _maximum_cosine(
                context_vectors,
                item.context if len(item.context) else item.content[None, :],
            )
            for item in eligible
        ])
        context = np.clip(
            (context - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0,
        )
    policy = project_reasoning_policies(
        reasoning_policies, eligible, reality_id=root.reality_id, scope_id=prompt.scope_id,
    )
    return FlowProblem(
        prompt.request_id, tuple(item.mumbrane_id for item in eligible), start, goal, matrix,
        root.maximum_depth, root.energy_value("prompt_weight"),
        root.energy_value("compatibility_weight"),
        root.energy_value("length_cost") * policy.length_factor, cues, context,
        policy.bias if policy.policy_ids else None,
        float(root.reasoning_value("policy_weight")) if policy.policy_ids and root.revision.endswith("-17") else (0.25 if policy.policy_ids else 0.0),
        policy.policy_ids, policy.policy_sha256 if policy.policy_ids else "",
    )


def raw_v16_problem_features(
    root: RootProgram,
    prompt: PromptBoundary,
    mumbranes: tuple[LoadedMumbrane, ...],
    start_vectors: np.ndarray,
    goal_vectors: np.ndarray,
    context_vectors: np.ndarray,
) -> dict[str, object]:
    """Return pre-threshold v16 scores for sealed offline calibration."""
    if not root.revision.endswith(("-16", "-17")):
        raise ValueError("RAW_ENERGY_ROOT_INVALID")
    eligible = tuple(sorted(
        (item for item in mumbranes if _visible_for_prompt(root, prompt, item)),
        key=lambda item: item.mumbrane_id,
    ))
    start = np.array([
        _maximum_cosine(start_vectors, item.inbound if len(item.inbound) else item.content[None, :])
        for item in eligible
    ])
    goal = np.array([
        _maximum_cosine(goal_vectors, item.outbound if len(item.outbound) else item.content[None, :])
        for item in eligible
    ])
    context = np.array([
        _maximum_cosine(
            context_vectors,
            item.context if len(item.context) else item.content[None, :],
        )
        for item in eligible
    ])
    compatibility = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
    for left, source in enumerate(eligible):
        for right, target in enumerate(eligible):
            score = 0.0 if left == right else _maximum_cosine(source.outbound, target.inbound)
            if source.polarity != target.polarity and float(source.content @ target.content) >= 0.9:
                score = 0.0
            score *= (source.authority * target.authority) ** 0.5
            score *= (source.confidence * target.confidence) ** 0.5
            compatibility[left, right] = score
    return {
        "mumbrane_ids": tuple(item.mumbrane_id for item in eligible),
        "source_ids": tuple(item.source_id for item in eligible),
        "terminal_texts": tuple(
            item.outbound_identity_texts[0] if item.outbound_identity_texts else ""
            for item in eligible
        ),
        "start_relevance": start,
        "goal_relevance": goal,
        "context_relevance": context,
        "compatibility": compatibility,
    }


def path_energy(problem: FlowProblem, path: tuple[int, ...]) -> float:
    value = problem.length_cost * len(path)
    value -= problem.prompt_weight * float(problem.start_relevance[path[0]])
    value -= problem.prompt_weight * float(problem.goal_relevance[path[-1]])
    value -= problem.compatibility_weight * sum(
        float(problem.compatibility[left, right]) for left, right in pairwise(path)
    )
    if problem.cue_relevance is not None:
        # ponytail: cues are a bounded ordered path check, not a second graph.
        value -= problem.prompt_weight * sum(float(problem.cue_relevance[index, path[index]])
                                             for index in range(min(len(path), len(problem.cue_relevance))))
    if problem.context_relevance is not None:
        value -= problem.compatibility_weight * sum(
            float(problem.context_relevance[index]) for index in path
        )
    if problem.policy_bias is not None:
        value -= problem.policy_weight * sum(float(problem.policy_bias[index]) for index in path)
    return float(value)


def relaxed_energy(problem: FlowProblem, activations: np.ndarray) -> float:
    value = problem.length_cost * activations.shape[0]
    value -= problem.prompt_weight * float(activations[0] @ problem.start_relevance)
    value -= problem.prompt_weight * float(activations[-1] @ problem.goal_relevance)
    for left, right in pairwise(activations):
        value -= problem.compatibility_weight * float(left @ problem.compatibility @ right)
    if problem.cue_relevance is not None:
        for index in range(min(len(activations), len(problem.cue_relevance))):
            value -= problem.prompt_weight * float(activations[index] @ problem.cue_relevance[index])
    if problem.context_relevance is not None:
        for activation in activations:
            value -= problem.compatibility_weight * float(
                activation @ problem.context_relevance
            )
    if problem.policy_bias is not None:
        for activation in activations:
            value -= problem.policy_weight * float(activation @ problem.policy_bias)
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
    if problem.cue_relevance is not None:
        for index in range(min(len(result), len(problem.cue_relevance))):
            result[index] -= problem.prompt_weight * problem.cue_relevance[index]
    if problem.context_relevance is not None:
        result -= problem.compatibility_weight * problem.context_relevance
    if problem.policy_bias is not None:
        result -= problem.policy_weight * problem.policy_bias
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


def _semantic_dp_candidates(problem: FlowProblem) -> list[tuple[float, tuple[int, ...], np.ndarray]]:
    """Discrete projection of the bounded v18 assembly; verifier rebuilds it independently."""
    states: list[list[tuple[float, tuple[int, ...]]]] = [
        [(path_energy(problem, (index,)), (index,))]
        for index in range(len(problem.mumbrane_ids))
    ]
    complete: list[tuple[float, tuple[int, ...]]] = []
    for depth in range(1, problem.maximum_depth + 1):
        complete.extend(row for rows in states for row in rows)
        if depth == problem.maximum_depth:
            break
        following: list[list[tuple[float, tuple[int, ...]]]] = []
        for target in range(len(problem.mumbrane_ids)):
            rows = [
                (path_energy(problem, (*path, target)), (*path, target))
                for source_rows in states for _, path in source_rows
                if target not in path and problem.compatibility[path[-1], target] >= 0
            ]
            following.append(sorted(rows, key=lambda item: (item[0], item[1]))[:2])
        states = following
    selected = []
    seen: set[frozenset[int]] = set()
    for energy, path in sorted(complete, key=lambda item: (item[0], item[1])):
        identity = frozenset(path)
        if identity in seen:
            continue
        seen.add(identity)
        values = np.zeros((len(path), len(problem.mumbrane_ids)), dtype=np.float64)
        for phase, index in enumerate(path):
            values[phase, index] = 1.0
        selected.append((energy, path, values))
        if len(selected) == 2:
            break
    return selected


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
            if problem.null_energy is not None:
                used: set[int] = set()
                selected = []
                for row in values:
                    index = next(
                        (item for item in sorted(
                            range(len(row)),
                            key=lambda item: (-float(row[item]), problem.mumbrane_ids[item]),
                        ) if item not in used),
                        int(np.argmax(row)),
                    )
                    selected.append(index)
                    used.add(index)
                path = tuple(selected)
            else:
                path = tuple(int(np.argmax(row)) for row in values)
            candidates.append((path_energy(problem, path), path, values.copy()))
    if problem.null_energy is not None:
        candidates.extend(_semantic_dp_candidates(problem))
        for index in range(len(problem.mumbrane_ids)):
            values = np.zeros((1, len(problem.mumbrane_ids)), dtype=np.float64)
            values[0, index] = 1.0
            candidates.append((path_energy(problem, (index,)), (index,), values))
        candidates = [item for item in candidates if len(set(item[1])) == len(item[1])]
    candidates.sort(key=lambda item: (
        item[0], tuple(problem.mumbrane_ids[index] for index in item[1]),
    ))
    energy, path, values = candidates[0]
    alternatives = [item[0] for item in candidates[1:] if (
        frozenset(item[1]) != frozenset(path)
        if problem.null_energy is not None else item[1] != path
    )]
    if problem.null_energy is not None:
        alternatives.append(float(problem.null_energy))
        if float(problem.null_energy) <= energy:
            return OptimizationResult(
                "abstain", (), (), (), float(problem.null_energy),
                float(energy - problem.null_energy), tuple(trace), ("NULL_STATE_SELECTED",),
            )
    margin = min(alternatives, default=1e12) - energy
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
