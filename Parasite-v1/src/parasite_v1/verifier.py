"""Independent exact path replay and grounded-result authorization."""

from __future__ import annotations

from dataclasses import replace
from itertools import pairwise

import numpy as np

from .contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    FlowProblem,
    OptimizationResult,
    OracleCertificate,
    PromptBoundary,
    RequestField,
    RootProgram,
    digest,
    plain,
)
from .field import LoadedMumbrane


def _energy(problem: FlowProblem, path: tuple[int, ...]) -> float:
    value = problem.length_cost * len(path)
    value -= problem.prompt_weight * float(problem.start_relevance[path[0]])
    value -= problem.prompt_weight * float(problem.goal_relevance[path[-1]])
    for left, right in pairwise(path):
        value -= problem.compatibility_weight * float(problem.compatibility[left, right])
    return float(value)


def _top_two(rows: list[tuple[float, tuple[int, ...]]]) -> list[tuple[float, tuple[int, ...]]]:
    output = []
    for row in sorted(rows, key=lambda item: (item[0], item[1])):
        if row[1] not in {item[1] for item in output}:
            output.append(row)
        if len(output) == 2:
            break
    return output


def solve_oracle(problem: FlowProblem) -> OracleCertificate:
    size = len(problem.mumbrane_ids)
    states = [
        [(
            -problem.prompt_weight * float(problem.start_relevance[index])
            + problem.length_cost,
            (index,),
        )]
        if problem.start_relevance[index] > 0
        else []
        for index in range(size)
    ]
    complete = []
    for depth in range(1, problem.maximum_depth + 1):
        for end, rows in enumerate(states):
            if problem.goal_relevance[end] <= 0:
                continue
            complete.extend(
                (cost - problem.prompt_weight * float(problem.goal_relevance[end]), path)
                for cost, path in rows
            )
        if depth == problem.maximum_depth:
            break
        following = []
        for target in range(size):
            candidates = []
            for source, rows in enumerate(states):
                if problem.compatibility[source, target] < 0:
                    continue
                edge = -problem.compatibility_weight * float(
                    problem.compatibility[source, target]
                )
                candidates.extend(
                    (cost + edge + problem.length_cost, (*path, target))
                    for cost, path in rows
                )
            following.append(_top_two(candidates))
        states = following
    best = _top_two(complete)
    if not best:
        return OracleCertificate(
            (), (), 0.0, 0.0, 0.0, False,
            ("NO_SATISFIABLE_PATH",),
        )
    if len(best) < 2:
        best.append((1e12, ()))
    optimum, runner = best
    repeated = (
        len(set(optimum[1])) != len(optimum[1])
        or len(set(runner[1])) != len(runner[1])
    )
    failures = ("UNSUPPORTED_CYCLE",) if repeated else ()
    return OracleCertificate(
        optimum[1], runner[1], optimum[0], runner[0],
        float(runner[0] - optimum[0]), not repeated, failures,
    )


def _causal_support(problem: FlowProblem, path: tuple[int, ...]) -> bool:
    for removed in set(path):
        keep = tuple(index for index in range(len(problem.mumbrane_ids)) if index != removed)
        if not keep:
            continue
        changed = FlowProblem(
            problem.problem_id,
            tuple(problem.mumbrane_ids[index] for index in keep),
            problem.start_relevance[list(keep)], problem.goal_relevance[list(keep)],
            problem.compatibility[np.ix_(keep, keep)],
            problem.maximum_depth, problem.prompt_weight,
            problem.compatibility_weight, problem.length_cost,
        )
        mapped = tuple(keep[index] for index in solve_oracle(changed).optimum_path)
        if mapped == path:
            return False
    return True


def _normalize(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    norms = np.linalg.norm(array, axis=-1, keepdims=True)
    return array / np.maximum(norms, 1e-12)


def _cosine(left: np.ndarray, right: np.ndarray) -> float:
    if not len(left) or not len(right):
        return 0.0
    return float(np.max(_normalize(left) @ _normalize(right).T))


def _verified_identity_compatibility(
    source: LoadedMumbrane, target: LoadedMumbrane
) -> float:
    values = []
    for left, outbound_key in enumerate(source.outbound_identity_keys):
        for right, inbound_key in enumerate(target.inbound_identity_keys):
            if outbound_key == inbound_key:
                values.append(float((
                    _normalize(source.outbound[left:left + 1])
                    @ _normalize(target.inbound[right:right + 1]).T
                )[0, 0]))
    return max(values, default=0.0)


def _verified_prompt_relevance(
    rows: tuple, item: LoadedMumbrane, direction: str, fallback: np.ndarray
) -> float:
    selected = tuple(row for row in rows if row.kind == direction)
    keyed = tuple(row for row in selected if row.identity_key is not None)
    band = item.inbound if direction == "start" else item.outbound
    keys = item.inbound_identity_keys if direction == "start" else item.outbound_identity_keys
    if any(row.identity_key == "*" for row in keyed):
        return float(bool(len(band)))
    if keyed:
        values = []
        for row in keyed:
            for index, key in enumerate(keys):
                if row.identity_key == key:
                    values.append(float((
                        _normalize(np.asarray(row.vector)[None, :])
                        @ _normalize(band[index:index + 1]).T
                    )[0, 0]))
        return max(values, default=0.0)
    return _cosine(fallback, band if len(band) else item.content[None, :])


def rebuild_problem(
    root: RootProgram,
    prompt: PromptBoundary,
    mumbranes: tuple[LoadedMumbrane, ...],
    start_vectors: np.ndarray,
    goal_vectors: np.ndarray,
    request_field: RequestField | None = None,
) -> FlowProblem:
    """Recompute the public field without consuming optimizer-owned state."""
    eligible = tuple(sorted((
        item for item in mumbranes
        if item.directional_evidence_eligible
        and item.confidence >= root.semantic_confidence_threshold
        and item.scope_id in {"global", prompt.scope_id}
        and (
            (
                prompt.requested_time is None
                and item.valid_from is None
                and item.valid_to is None
            )
            or (
                prompt.requested_time is not None
                and (item.valid_from is None or item.valid_from <= prompt.requested_time)
                and (item.valid_to is None or prompt.requested_time <= item.valid_to)
            )
        )
    ), key=lambda item: item.mumbrane_id))
    if not eligible:
        raise ValueError("FIELD_HAS_NO_DIRECTIONAL_EVIDENCE")
    if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13"} and request_field is not None:
        start = np.array([_verified_prompt_relevance(
            request_field.prompt_mumbranes, item, "start", start_vectors,
        ) for item in eligible])
        goal = np.array([_verified_prompt_relevance(
            request_field.prompt_mumbranes, item, "goal", goal_vectors,
        ) for item in eligible])
    else:
        start = np.array([
            _cosine(start_vectors, item.inbound if len(item.inbound) else item.content[None, :])
            for item in eligible
        ])
        goal = np.array([
            _cosine(goal_vectors, item.outbound if len(item.outbound) else item.content[None, :])
            for item in eligible
        ])
    matrix = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
    for left, source in enumerate(eligible):
        for right, target in enumerate(eligible):
            value = (
                _verified_identity_compatibility(source, target)
                if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13"}
                else _cosine(source.outbound, target.inbound)
            )
            if left == right:
                value = 0.0
            elif source.source_id == target.source_id and not root.revision.endswith("-13"):
                value *= 0.5
            if (
                source.context.size
                and target.context.size
                and _cosine(source.context, target.context)
                < root.energy_value("compatibility_floor")
            ):
                value = 0.0
            if source.polarity != target.polarity and float(
                source.content @ target.content
            ) >= 0.9:
                value = 0.0
            value *= (source.authority * target.authority) ** 0.5
            value *= (source.confidence * target.confidence) ** 0.5
            matrix[left, right] = value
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


def verify_independent(
    proposal: OptimizationResult,
    root: RootProgram,
    prompt: PromptBoundary,
    generation_sha256: str,
    mumbranes: tuple[LoadedMumbrane, ...],
    start_vectors: np.ndarray,
    goal_vectors: np.ndarray,
    request_field: RequestField | None = None,
) -> tuple[OracleCertificate, CanonicalGroundedResult]:
    if request_field is not None and request_field.generation_sha256 != generation_sha256:
        raise ValueError("REQUEST_FIELD_GENERATION_INVALID")
    problem = rebuild_problem(
        root, prompt, mumbranes, start_vectors, goal_vectors, request_field,
    )
    return verify(
        problem, proposal, root, prompt, generation_sha256, mumbranes,
        goal_vectors=goal_vectors,
    )


def verify(
    problem: FlowProblem,
    proposal: OptimizationResult,
    root: RootProgram,
    prompt: PromptBoundary,
    generation_sha256: str,
    mumbranes: tuple[LoadedMumbrane, ...],
    *,
    goal_vectors: np.ndarray | None = None,
) -> tuple[OracleCertificate, CanonicalGroundedResult]:
    oracle = solve_oracle(problem)
    failures = list(oracle.failure_codes)
    if proposal.selected_path != oracle.optimum_path:
        failures.append("OPTIMIZER_ORACLE_DISAGREEMENT")
    if abs(proposal.energy - oracle.optimum_energy) > 1e-8:
        failures.append("OPTIMIZER_ENERGY_DISAGREEMENT")
    if oracle.margin < root.energy_value("acceptance_margin"):
        failures.append("MARGIN_INSUFFICIENT")
    if oracle.optimum_path and not _causal_support(problem, oracle.optimum_path):
        failures.append("CAUSAL_SUPPORT_FAILED")
    by_id = {item.mumbrane_id: item for item in mumbranes}
    selected_ids = tuple(problem.mumbrane_ids[index] for index in oracle.optimum_path)
    selected = tuple(by_id[item] for item in selected_ids if item in by_id)
    if len(selected) != len(selected_ids):
        failures.append("FIELD_MEMBERSHIP_INVALID")
    disposition = "abstain" if failures else "answer"
    claims = ()
    supporting = tuple(item.segment for item in selected)
    tensions = ()
    if selected and not failures:
        terminal = selected[-1]
        grounding = terminal.segment
        if terminal.outbound_spans and goal_vectors is not None and len(goal_vectors):
            similarities = _normalize(terminal.outbound) @ _normalize(goal_vectors).T
            grounding = terminal.outbound_spans[int(np.argmax(np.max(similarities, axis=1)))]
        text = grounding.text
        if terminal.polarity == "negative" and not text.casefold().startswith("not "):
            text = f"Not: {text}"
        claim_id = digest(("claim/1", terminal.mumbrane_id, text))
        claims = (CanonicalClaim(
            claim_id, digest(("realization/1", claim_id, text)), text,
            tuple(item.mumbrane_id for item in selected),
        ),)
        opposite = [
            item for item in mumbranes
            if item.polarity != terminal.polarity
            and float(item.content @ terminal.content) >= 0.9
        ]
        if opposite:
            tensions = tuple(item.segment.text for item in opposite)
            if root.revision == "parasite-root/vector-native-13":
                failures.append("CONTRADICTION_UNRESOLVED")
                disposition = "abstain"
                claims = ()
            else:
                disposition = "tension"
    base = CanonicalGroundedResult(
        disposition, claims, tensions, failures[0] if failures else None,
        selected_ids if not failures else (), supporting if not failures else (),
        oracle.optimum_energy, oracle.margin, root.sha256, generation_sha256,
        prompt.prompt_sha256, digest(proposal.trace), digest(oracle), "",
    )
    result_sha256 = digest({key: value for key, value in plain(base).items()
                            if key != "result_sha256"})
    return replace(oracle, verified=not failures, failure_codes=tuple(failures)), replace(
        base, result_sha256=result_sha256,
    )
