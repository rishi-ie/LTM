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
    if problem.cue_relevance is not None:
        value -= problem.prompt_weight * sum(float(problem.cue_relevance[index, path[index]])
                                             for index in range(min(len(path), len(problem.cue_relevance))))
    if problem.context_relevance is not None:
        value -= problem.compatibility_weight * sum(
            float(problem.context_relevance[index]) for index in path
        )
    if problem.policy_bias is not None:
        value -= problem.policy_weight * sum(float(problem.policy_bias[index]) for index in path)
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
            - (problem.prompt_weight * float(problem.cue_relevance[0, index])
               if problem.cue_relevance is not None and len(problem.cue_relevance) else 0.0)
            - (problem.compatibility_weight * float(problem.context_relevance[index])
               if problem.context_relevance is not None else 0.0)
            - (problem.policy_weight * float(problem.policy_bias[index])
               if problem.policy_bias is not None else 0.0)
            + problem.length_cost,
            (index,),
        )]
        if problem.start_relevance[index] > 0 or problem.null_energy is not None
        else []
        for index in range(size)
    ]
    complete = []
    for depth in range(1, problem.maximum_depth + 1):
        for end, rows in enumerate(states):
            if problem.goal_relevance[end] <= 0 and problem.null_energy is None:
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
                if problem.cue_relevance is not None and depth < len(problem.cue_relevance):
                    edge -= problem.prompt_weight * float(problem.cue_relevance[depth, target])
                if problem.context_relevance is not None:
                    edge -= problem.compatibility_weight * float(
                        problem.context_relevance[target]
                    )
                if problem.policy_bias is not None:
                    edge -= problem.policy_weight * float(problem.policy_bias[target])
                candidates.extend(
                    (cost + edge + problem.length_cost, (*path, target))
                    for cost, path in rows
                    if problem.null_energy is None or target not in path
                )
            following.append(_top_two(candidates))
        states = following
    if problem.null_energy is not None:
        complete.append((float(problem.null_energy), ()))
    if problem.null_energy is not None:
        best = []
        seen: set[frozenset[int]] = set()
        for row in sorted(complete, key=lambda item: (item[0], item[1])):
            identity = frozenset(row[1])
            if identity not in seen:
                seen.add(identity)
                best.append(row)
            if len(best) == 2:
                break
    else:
        best = _top_two(complete)
    if not best:
        return OracleCertificate(
            (), (), 0.0, 0.0, 0.0, False,
            ("NO_SATISFIABLE_PATH",),
        )
    if len(best) < 2:
        best.append((1e12, ()))
    optimum, runner = best
    if problem.null_energy is not None and runner[0] - optimum[0] < 0.05:
        return OracleCertificate(
            (), runner[1], optimum[0], runner[0], float(runner[0] - optimum[0]),
            True, (),
        )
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
            None if problem.cue_relevance is None else problem.cue_relevance[:, list(keep)],
            None if problem.context_relevance is None else problem.context_relevance[list(keep)],
            None if problem.policy_bias is None else problem.policy_bias[list(keep)],
            problem.policy_weight, problem.reasoning_policy_ids,
            problem.reasoning_policy_sha256, problem.null_energy,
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


def _semantic_relevance(vectors: np.ndarray, item: LoadedMumbrane) -> float:
    bands = (item.content[None, :], item.inbound, item.outbound, item.context)
    return max((_cosine(vectors, band) for band in bands if len(band)), default=0.0)


def _semantic_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    content = _cosine(source.content[None, :], target.content[None, :])
    if source.segment.text == target.segment.text:
        content = 0.0
    return max(
        content,
        _verified_identity_compatibility(source, target),
        _cosine(source.outbound, target.inbound),
    )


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


_BIDIRECTIONAL = frozenset({"identity", "membership", "attribute", "authorship", "kinship", "location"})


def _v15_identity_compatibility(source: LoadedMumbrane, target: LoadedMumbrane) -> float:
    orientations = lambda item: (((item.inbound, item.inbound_identity_keys), (item.outbound, item.outbound_identity_keys)),
                                 ((item.outbound, item.outbound_identity_keys), (item.inbound, item.inbound_identity_keys))) if set(item.relation_families) & _BIDIRECTIONAL else (((item.inbound, item.inbound_identity_keys), (item.outbound, item.outbound_identity_keys)),)
    values = []
    for (_unused, (left_band, left_keys)) in orientations(source):
        for ((right_band, right_keys), _unused) in orientations(target):
            for left, key in enumerate(left_keys):
                for right, other in enumerate(right_keys):
                    if key == other:
                        values.append(float((_normalize(left_band[left:left + 1]) @ _normalize(right_band[right:right + 1]).T)[0, 0]))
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


def _verified_reasoning_projection(
    policies: tuple, mumbranes: tuple[LoadedMumbrane, ...], root: RootProgram,
    prompt: PromptBoundary,
) -> tuple[tuple[str, ...], str, np.ndarray, float]:
    """Independently rebuild bounded policy coefficients from sealed rows."""
    active = tuple(sorted((item for item in policies if (
        item.reality_id == root.reality_id and item.scope_id in {"global", prompt.scope_id}
    )), key=lambda item: item.mumbrane_id))
    values: dict[tuple[str, str | None], float] = {}
    for item in active:
        key = item.opcode, item.selector
        if key in values and values[key] != item.factor:
            raise ValueError("REASONING_POLICY_CONFLICT")
        values[key] = item.factor
    bias = np.zeros(len(mumbranes), dtype=np.float64)
    for (opcode, selector), factor in sorted(values.items()):
        if opcode == "tier_preference":
            bias += np.array([np.log(factor) if item.tier == selector else 0.0
                              for item in mumbranes])
        elif opcode == "authority_preference":
            bias += np.array([np.log(1.0 + (factor - 1.0) * item.authority)
                              for item in mumbranes])
    policy_ids = tuple(item.mumbrane_id for item in active)
    length_factor = values.get(("shorter_paths", None), 1.0)
    payload = {
        "revision": "reasoning-policy-projection-v1", "policy_ids": policy_ids,
        "instructions": tuple((opcode, selector, factor)
                              for (opcode, selector), factor in sorted(values.items())),
        "mumbrane_ids": tuple(item.mumbrane_id for item in mumbranes),
        "bias": bias, "length_factor": length_factor,
    }
    return policy_ids, digest(payload), bias, length_factor


def rebuild_problem(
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
    """Recompute the public field without consuming optimizer-owned state."""
    eligible = tuple(sorted((
        item for item in mumbranes
        if (root.revision == "parasite-root/vector-native-18" or (
            item.directional_evidence_eligible
            and item.confidence >= root.semantic_confidence_threshold
        ))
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
    if root.revision == "parasite-root/vector-native-18":
        queries = context_vectors if context_vectors is not None and len(context_vectors) else np.vstack((start_vectors, goal_vectors))
        relevance = np.array([_semantic_relevance(queries, item) for item in eligible])
        matrix = np.zeros((len(eligible), len(eligible)), dtype=np.float64)
        for left, source in enumerate(eligible):
            for right, target in enumerate(eligible):
                if left == right:
                    continue
                value = _semantic_compatibility(source, target)
                if source.polarity != target.polarity and float(source.content @ target.content) >= 0.9:
                    value = 0.0
                matrix[left, right] = value * (source.authority * target.authority) ** 0.5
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
        policy_ids, policy_sha256, policy_bias, length_factor = _verified_reasoning_projection(
            reasoning_policies, eligible, root, prompt,
        )
        return FlowProblem(
            prompt.request_id, tuple(item.mumbrane_id for item in eligible),
            np.zeros_like(relevance), np.zeros_like(relevance), matrix, root.maximum_depth,
            root.energy_value("prompt_weight"), root.energy_value("compatibility_weight"),
            root.energy_value("length_cost") * length_factor,
            None, relevance * (
                root.energy_value("prompt_weight") / root.energy_value("compatibility_weight")
            ), policy_bias if policy_ids else None,
            float(root.reasoning_value("policy_weight")) if policy_ids else 0.0,
            policy_ids, policy_sha256 if policy_ids else "", 0.0,
        )
    if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15"} and request_field is not None:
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
                (_v15_identity_compatibility(source, target) if root.revision.endswith("-15") else _verified_identity_compatibility(source, target))
                if root.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15"}
                else _cosine(source.outbound, target.inbound)
            )
            if left == right:
                value = 0.0
            elif source.source_id == target.source_id and not root.revision.endswith(("-13", "-14", "-16", "-17")):
                value *= 0.5
            if (
                not root.revision.endswith(("-16", "-17"))
                and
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
    if root.revision in {"parasite-root/vector-native-14", "parasite-root/vector-native-15"} and prompt.goal_mode == "open":
        inbound_keys = {key for item in eligible for key in item.inbound_identity_keys}
        goal = np.array([
            _cosine(goal_vectors, item.outbound) if any(
                key not in inbound_keys for key in item.outbound_identity_keys
            ) else 0.0
            for item in eligible
        ])
    goal = np.clip((goal - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0)
    cues = None
    if root.revision.endswith("-15") and cue_vectors is not None and len(cue_vectors):
        cues = np.array([[
            _cosine(vector[None, :], item.context if len(item.context) else item.content[None, :])
            for item in eligible
        ] for vector in cue_vectors])
    context = None
    if root.revision.endswith(("-16", "-17")) and context_vectors is not None and len(context_vectors):
        context = np.array([
            _cosine(
                context_vectors,
                item.context if len(item.context) else item.content[None, :],
            )
            for item in eligible
        ])
        context = np.clip(
            (context - relevance_floor) / (1.0 - relevance_floor), 0.0, 1.0,
        )
    policy_ids, policy_sha256, policy_bias, length_factor = _verified_reasoning_projection(
        reasoning_policies, eligible, root, prompt,
    )
    return FlowProblem(
        prompt.request_id, tuple(item.mumbrane_id for item in eligible), start, goal, matrix,
        root.maximum_depth, root.energy_value("prompt_weight"),
        root.energy_value("compatibility_weight"),
        root.energy_value("length_cost") * length_factor, cues, context,
        policy_bias if policy_ids else None,
        float(root.reasoning_value("policy_weight")) if policy_ids and root.revision.endswith("-17") else (0.25 if policy_ids else 0.0),
        policy_ids, policy_sha256 if policy_ids else "",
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
    cue_vectors: np.ndarray | None = None,
    context_vectors: np.ndarray | None = None,
    reasoning_policies: tuple = (),
) -> tuple[OracleCertificate, CanonicalGroundedResult]:
    if request_field is not None and request_field.generation_sha256 != generation_sha256:
        raise ValueError("REQUEST_FIELD_GENERATION_INVALID")
    problem = rebuild_problem(
        root, prompt, mumbranes, start_vectors, goal_vectors, request_field, cue_vectors,
        context_vectors, reasoning_policies,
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
    if problem.null_energy is None and oracle.margin < root.energy_value("acceptance_margin"):
        failures.append("MARGIN_INSUFFICIENT")
    if oracle.optimum_path and not _causal_support(problem, oracle.optimum_path):
        failures.append("CAUSAL_SUPPORT_FAILED")
    if problem.cue_relevance is not None and (
        len(oracle.optimum_path) < len(problem.cue_relevance) or any(
            problem.cue_relevance[index, item] < root.energy_value("relevance_floor")
            for index, item in enumerate(oracle.optimum_path[:len(problem.cue_relevance)])
        )
    ):
        failures.append("RELATION_CUES_UNSATISFIED")
    by_id = {item.mumbrane_id: item for item in mumbranes}
    selected_ids = tuple(problem.mumbrane_ids[index] for index in oracle.optimum_path)
    selected = tuple(by_id[item] for item in selected_ids if item in by_id)
    if len(selected) != len(selected_ids):
        failures.append("FIELD_MEMBERSHIP_INVALID")
    disposition = "abstain" if failures or (
        problem.null_energy is not None and not oracle.optimum_path
    ) else "answer"
    claims = ()
    supporting = tuple(item.segment for item in selected)
    tensions = ()
    if selected and not failures and root.revision == "parasite-root/vector-native-18":
        claims = tuple(CanonicalClaim(
            digest(("claim/2", item.mumbrane_id, item.segment.text)),
            digest(("realization/2", item.mumbrane_id, item.segment.text)),
            item.segment.text, (item.mumbrane_id,),
        ) for item in selected)
    elif selected and not failures:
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
            if root.revision in {"parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17", "parasite-root/vector-native-18"}:
                failures.append("CONTRADICTION_UNRESOLVED")
                disposition = "abstain"
                claims = ()
            else:
                disposition = "tension"
    policy_energy = (
        (problem.length_cost - root.energy_value("length_cost")) * len(oracle.optimum_path)
        - (problem.policy_weight * sum(float(problem.policy_bias[index]) for index in oracle.optimum_path)
           if problem.policy_bias is not None else 0.0)
    )
    base = CanonicalGroundedResult(
        disposition, claims, tensions, failures[0] if failures else None,
        selected_ids if not failures else (), supporting if not failures else (),
        oracle.optimum_energy, oracle.margin, root.sha256, generation_sha256,
        prompt.prompt_sha256, digest(proposal.trace), digest(oracle), "",
        problem.reasoning_policy_ids, problem.reasoning_policy_sha256, policy_energy,
    )
    result_sha256 = digest({key: value for key, value in plain(base).items()
                            if key != "result_sha256"})
    return replace(oracle, verified=not failures, failure_codes=tuple(failures)), replace(
        base, result_sha256=result_sha256,
    )
