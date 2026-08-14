"""Two-window frontier execution for the Root v4 milestone."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from .contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    FrontierOptimizationResult,
    FrontierState,
    FrontierWindowResult,
    IdentityIndex,
    IdentityPosting,
    OracleCertificate,
    PromptBoundary,
    PromptMumbrane,
    RequestField,
    RootProgram,
    digest,
    plain,
)
from .field import LoadedMumbrane
from .optimizer import build_problem, identity_compatibility, optimize, path_energy
from .verifier import solve_oracle


def build_identity_index(mumbranes: tuple[LoadedMumbrane, ...]) -> IdentityIndex:
    inbound = tuple(sorted(
        IdentityPosting(key, item.mumbrane_id, slot)
        for item in mumbranes for slot, key in enumerate(item.inbound_identity_keys)
    ))
    outbound = tuple(sorted(
        IdentityPosting(key, item.mumbrane_id, slot)
        for item in mumbranes for slot, key in enumerate(item.outbound_identity_keys)
    ))
    return IdentityIndex(inbound, outbound, digest((inbound, outbound)))


def _eligible(
    root: RootProgram, prompt: PromptBoundary, mumbranes: tuple[LoadedMumbrane, ...],
) -> tuple[LoadedMumbrane, ...]:
    return tuple(sorted((item for item in mumbranes if (
        item.directional_evidence_eligible
        and item.confidence >= root.semantic_confidence_threshold
        and item.scope_id in {"global", prompt.scope_id}
        and (
            (prompt.requested_time is None and item.valid_from is None and item.valid_to is None)
            or (
                prompt.requested_time is not None
                and (item.valid_from is None or item.valid_from <= prompt.requested_time)
                and (item.valid_to is None or prompt.requested_time <= item.valid_to)
            )
        )
    )), key=lambda item: item.mumbrane_id))


def align_prompt_mumbranes(
    rows: tuple[PromptMumbrane, ...], mumbranes: tuple[LoadedMumbrane, ...]
) -> tuple[PromptMumbrane, ...]:
    """Resolve MiniMax-grounded boundaries against exact stored endpoint text."""
    resolved = []
    for row in rows:
        candidates: dict[str, tuple[str, np.ndarray]] = {}
        for item in mumbranes:
            texts = item.inbound_identity_texts if row.kind == "start" else item.outbound_identity_texts
            keys = item.inbound_identity_keys if row.kind == "start" else item.outbound_identity_keys
            band = item.inbound if row.kind == "start" else item.outbound
            for slot, (text, key) in enumerate(zip(texts, keys, strict=True)):
                if text and text in row.span.text:
                    candidates.setdefault(key, (text, band[slot]))
        if row.identity_key in candidates:
            candidates = {row.identity_key: candidates[row.identity_key]}
        if not candidates:
            raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
        if len(candidates) != 1:
            raise ValueError("PROMPT_IDENTITY_AMBIGUOUS")
        key, (text, vector) = next(iter(candidates.items()))
        resolved.append(replace(
            row, identity_text=text, identity_key=key,
            vector=tuple(float(value) for value in vector),
        ))
    kinds = {item.kind for item in resolved}
    if kinds != {"start", "goal"}:
        raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
    return tuple(resolved)


def _posting_map(index: IdentityIndex) -> dict[str, tuple[str, ...]]:
    values: dict[str, list[str]] = defaultdict(list)
    for row in index.inbound:
        if row.mumbrane_id not in values[row.identity_key]:
            values[row.identity_key].append(row.mumbrane_id)
    return {key: tuple(sorted(items)) for key, items in values.items()}


def _boundary_row(
    template: PromptMumbrane, kind: str, key: str, text: str, vector: np.ndarray,
) -> PromptMumbrane:
    return replace(
        template, kind=kind, identity_key=key, identity_text=text,
        vector=tuple(float(value) for value in vector),
        mumbrane_id=digest((template.request_id, kind, key, "frontier-boundary-v1")),
    )


def optimize_frontier(
    root: RootProgram,
    prompt: PromptBoundary,
    generation_sha256: str,
    mumbranes: tuple[LoadedMumbrane, ...],
    prompt_rows: tuple[PromptMumbrane, ...],
    *,
    checkpoint: Callable[[FrontierState, FrontierWindowResult], None] | None = None,
    resumed: tuple[FrontierState, tuple[FrontierWindowResult, ...]] | None = None,
) -> FrontierOptimizationResult:
    if not root.revision.endswith(("-4", "-5")):
        raise ValueError("FRONTIER_ROOT_REQUIRED")
    mumbranes = _eligible(root, prompt, mumbranes)
    by_id = {item.mumbrane_id: item for item in mumbranes}
    index = build_identity_index(mumbranes)
    inbound = _posting_map(index)
    starts = tuple(row for row in prompt_rows if row.kind == "start")
    goals = tuple(row for row in prompt_rows if row.kind == "goal")
    start_key, goal_key = starts[0].identity_key, goals[0].identity_key
    if start_key is None or goal_key is None:
        raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
    assembled: list[str] = []
    windows: list[FrontierWindowResult] = []
    frontier_keys = (start_key,)
    first_iteration = 1
    if resumed is not None:
        state, prior = resumed
        if state.generation_sha256 != generation_sha256:
            raise ValueError("FRONTIER_CHECKPOINT_GENERATION_INVALID")
        assembled.extend(state.assembled_mumbrane_ids)
        frontier_keys = state.frontier_identity_keys
        windows.extend(prior)
        first_iteration = state.iteration + 1
    max_iterations = int(root.frontier_value("maximum_iterations"))
    reached_goal = False
    for iteration in range(first_iteration, max_iterations + 1):
        local_ids: list[str] = []
        current_keys = frontier_keys
        reached_goal = False
        for _phase in range(1, root.maximum_depth + 1):
            candidates = sorted({identifier for key in current_keys for identifier in inbound.get(key, ())})
            if not candidates:
                return FrontierOptimizationResult(
                    "abstain", (), tuple(windows), 0.0, ("FRONTIER_EXHAUSTED",),
                )
            if len(candidates) != 1:
                return FrontierOptimizationResult(
                    "abstain", (), tuple(windows), 0.0, ("FRONTIER_BRANCHING_UNSUPPORTED",),
                )
            identifier = candidates[0]
            if identifier in assembled or identifier in local_ids:
                return FrontierOptimizationResult(
                    "abstain", (), tuple(windows), 0.0, ("UNSUPPORTED_CYCLE",),
                )
            local_ids.append(identifier)
            item = by_id[identifier]
            current_keys = tuple(sorted(set(item.outbound_identity_keys)))
            if goal_key in current_keys:
                reached_goal = True
                break
        selected = tuple(by_id[item] for item in local_ids)
        first = selected[0]
        last = selected[-1]
        start_slot = next(
            slot for slot, key in enumerate(first.inbound_identity_keys) if key in frontier_keys
        )
        local_start = _boundary_row(
            starts[0], "start", first.inbound_identity_keys[start_slot],
            first.inbound_identity_texts[start_slot], first.inbound[start_slot],
        )
        if reached_goal:
            local_goal = goals[0]
        else:
            if not current_keys:
                return FrontierOptimizationResult(
                    "abstain", (), tuple(windows), 0.0, ("FRONTIER_EXHAUSTED",),
                )
            key = current_keys[0]
            slot = last.outbound_identity_keys.index(key)
            local_goal = _boundary_row(
                goals[0], "goal", key, last.outbound_identity_texts[slot], last.outbound[slot],
            )
        local_field = RequestField(
            generation_sha256, tuple(local_ids), (local_start, local_goal), index.index_sha256,
        )
        start_vectors = np.asarray([local_start.vector], dtype=np.float32)
        goal_vectors = np.asarray([local_goal.vector], dtype=np.float32)
        problem = build_problem(
            root, prompt, selected, start_vectors, goal_vectors, local_field,
        )
        proposal = optimize(problem, root)
        oracle = solve_oracle(problem)
        expected = tuple(problem.mumbrane_ids.index(identifier) for identifier in local_ids)
        if (
            proposal.selected_path != oracle.optimum_path
            or oracle.optimum_path != expected
            or abs(proposal.energy - oracle.optimum_energy) > 1e-8
            or not oracle.verified
            or oracle.margin < root.energy_value("acceptance_margin")
        ):
            return FrontierOptimizationResult(
                "abstain", (), tuple(windows), proposal.energy,
                ("FRONTIER_WINDOW_DISAGREEMENT",),
            )
        window = FrontierWindowResult(
            iteration, digest(problem), digest(proposal), digest(oracle), tuple(local_ids),
            oracle.optimum_energy, oracle.margin,
        )
        windows.append(window)
        assembled.extend(local_ids)
        frontier_keys = current_keys
        state_base = FrontierState(
            iteration, generation_sha256, tuple(assembled), frontier_keys,
            tuple(assembled), "",
        )
        state = replace(state_base, checkpoint_sha256=digest({
            key: value for key, value in plain(state_base).items() if key != "checkpoint_sha256"
        }))
        if checkpoint is not None:
            checkpoint(state, window)
        if reached_goal:
            break
    if not reached_goal:
        return FrontierOptimizationResult(
            "abstain", (), tuple(windows), 0.0, ("PATH_LIMIT_EXCEEDED",),
        )
    selected = tuple(by_id[item] for item in assembled)
    field = RequestField(generation_sha256, tuple(assembled), prompt_rows, index.index_sha256)
    problem = build_problem(
        root, prompt, selected,
        np.asarray([starts[0].vector], dtype=np.float32),
        np.asarray([goals[0].vector], dtype=np.float32), field,
    )
    energy = path_energy(
        problem, tuple(problem.mumbrane_ids.index(identifier) for identifier in assembled),
    )
    return FrontierOptimizationResult("candidate", tuple(assembled), tuple(windows), energy)


def _edge(source: LoadedMumbrane, target: LoadedMumbrane, root: RootProgram) -> float | None:
    value = identity_compatibility(source, target)
    if source.mumbrane_id == target.mumbrane_id:
        return None
    if source.source_id == target.source_id:
        value *= 0.5
    if source.context.size and target.context.size:
        left = source.context / np.maximum(np.linalg.norm(source.context, axis=1, keepdims=True), 1e-12)
        right = target.context / np.maximum(np.linalg.norm(target.context, axis=1, keepdims=True), 1e-12)
        if float(np.max(left @ right.T)) < root.energy_value("compatibility_floor"):
            return None
    if source.polarity != target.polarity and float(source.content @ target.content) >= 0.9:
        return None
    value *= (source.authority * target.authority) ** 0.5
    value *= (source.confidence * target.confidence) ** 0.5
    floor = root.energy_value("compatibility_floor")
    if value < floor:
        return None
    return float(np.clip((value - floor) / (1.0 - floor), 0.0, 1.0))


def _sparse_oracle(
    root: RootProgram,
    by_id: dict[str, LoadedMumbrane],
    inbound: dict[str, tuple[str, ...]],
    start_key: str,
    goal_key: str,
    excluded: frozenset[str] = frozenset(),
) -> tuple[OracleCertificate, tuple[str, ...]]:
    ids = tuple(sorted(identifier for identifier in by_id if identifier not in excluded))
    positions = {identifier: index for index, identifier in enumerate(ids)}
    starts = tuple(item for item in inbound.get(start_key, ()) if item not in excluded)
    states: dict[str, list[tuple[float, tuple[str, ...]]]] = {
        identifier: [(root.energy_value("length_cost") - root.energy_value("prompt_weight"), (identifier,))]
        for identifier in starts
    }
    complete: list[tuple[float, tuple[str, ...]]] = []
    for depth in range(1, int(root.frontier_value("maximum_path_length")) + 1):
        for identifier, rows in states.items():
            if goal_key in by_id[identifier].outbound_identity_keys:
                complete.extend((cost - root.energy_value("prompt_weight"), path) for cost, path in rows)
        if depth == int(root.frontier_value("maximum_path_length")):
            break
        following: dict[str, list[tuple[float, tuple[str, ...]]]] = defaultdict(list)
        for source_id, rows in states.items():
            source = by_id[source_id]
            targets = {
                target for key in source.outbound_identity_keys
                for target in inbound.get(key, ()) if target not in excluded
            }
            for target_id in targets:
                score = _edge(source, by_id[target_id], root)
                if score is None:
                    continue
                following[target_id].extend((
                    cost + root.energy_value("length_cost")
                    - root.energy_value("compatibility_weight") * score,
                    (*path, target_id),
                ) for cost, path in rows)
        states = {
            identifier: sorted(rows, key=lambda item: (item[0], item[1]))[:2]
            for identifier, rows in following.items()
        }
    best = []
    for row in sorted(complete, key=lambda item: (item[0], item[1])):
        if row[1] not in {item[1] for item in best}:
            best.append(row)
        if len(best) == 2:
            break
    if not best:
        return OracleCertificate(
            (), (), 0.0, 0.0, 0.0, False, ("NO_SATISFIABLE_PATH",),
        ), ids
    if len(best) == 1:
        best.append((1e12, ()))
    optimum, runner = best
    repeated = any(len(set(path)) != len(path) for _, path in (optimum, runner))
    return OracleCertificate(
        tuple(positions[item] for item in optimum[1]),
        tuple(positions[item] for item in runner[1]),
        optimum[0], runner[0], runner[0] - optimum[0], not repeated,
        ("UNSUPPORTED_CYCLE",) if repeated else (),
    ), ids


def verify_frontier_independent(
    proposal: FrontierOptimizationResult,
    root: RootProgram,
    prompt: PromptBoundary,
    generation_sha256: str,
    mumbranes: tuple[LoadedMumbrane, ...],
    prompt_rows: tuple[PromptMumbrane, ...],
) -> tuple[OracleCertificate, CanonicalGroundedResult]:
    """Rebuild a sparse global oracle without optimizer-owned window state."""
    mumbranes = _eligible(root, prompt, mumbranes)
    by_id = {item.mumbrane_id: item for item in mumbranes}
    index = build_identity_index(mumbranes)
    inbound = _posting_map(index)
    start_key = next(row.identity_key for row in prompt_rows if row.kind == "start")
    goal_key = next(row.identity_key for row in prompt_rows if row.kind == "goal")
    oracle, ids = _sparse_oracle(root, by_id, inbound, str(start_key), str(goal_key))
    optimum_ids = tuple(ids[index] for index in oracle.optimum_path)
    failures = list(oracle.failure_codes)
    if proposal.disposition != "candidate" or proposal.selected_mumbrane_ids != optimum_ids:
        failures.append("OPTIMIZER_ORACLE_DISAGREEMENT")
    if abs(proposal.energy - oracle.optimum_energy) > 1e-8:
        failures.append("OPTIMIZER_ENERGY_DISAGREEMENT")
    if oracle.margin < root.energy_value("acceptance_margin"):
        failures.append("MARGIN_INSUFFICIENT")
    if optimum_ids and any(
        tuple(other_ids[index] for index in changed.optimum_path) == optimum_ids
        for removed in optimum_ids
        for changed, other_ids in (
            _sparse_oracle(root, by_id, inbound, str(start_key), str(goal_key), frozenset({removed})),
        )
    ):
        failures.append("CAUSAL_SUPPORT_FAILED")
    selected = tuple(by_id[item] for item in optimum_ids)
    claims = ()
    supporting = ()
    if selected and not failures:
        terminal = selected[-1]
        slot = terminal.outbound_identity_keys.index(str(goal_key))
        grounding = terminal.outbound_spans[slot]
        text = grounding.text
        claim_id = digest(("claim/1", terminal.mumbrane_id, text))
        claims = (CanonicalClaim(
            claim_id, digest(("realization/1", claim_id, text)), text, optimum_ids,
        ),)
        supporting = tuple(item.segment for item in selected)
    base = CanonicalGroundedResult(
        "abstain" if failures else "answer", claims, (), failures[0] if failures else None,
        optimum_ids if not failures else (), supporting, oracle.optimum_energy, oracle.margin,
        root.sha256, generation_sha256, prompt.prompt_sha256, digest(proposal.windows),
        digest(oracle), "",
    )
    result = replace(base, result_sha256=digest({
        key: value for key, value in plain(base).items() if key != "result_sha256"
    }))
    return replace(oracle, verified=not failures, failure_codes=tuple(failures)), result
