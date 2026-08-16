"""Whole-applicable-field synchronous BEA solver."""

from __future__ import annotations

import math
from collections import defaultdict, deque

from ..contracts import digest
from .contracts import (
    AtomState,
    BEARoot,
    Candidate,
    EquilibriumCertificate,
    EquilibriumStep,
    FactorContribution,
    FieldFactor,
    FieldGeneration,
    LatentState,
    RequestProgram,
)


def applicable(factor: FieldFactor, request: RequestProgram) -> bool:
    if factor.reality_id != request.reality_id or factor.scope_id not in {
        "global",
        request.scope_id,
    }:
        return False
    if request.valid_at is None:
        return True
    return not (
        (factor.valid_from is not None and factor.valid_from > request.valid_at)
        or (factor.valid_to is not None and factor.valid_to < request.valid_at)
    )


def _key(literal) -> tuple[str, int]:
    return literal.atom_id, literal.polarity


def _check_acyclic(
    field: FieldGeneration, factors: tuple[FieldFactor, ...], maximum_depth: int
) -> None:
    nodes = {(atom.atom_id, polarity) for atom in field.atoms for polarity in (-1, 1)}
    outgoing: dict[tuple[str, int], list[tuple[str, int]]] = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for factor in factors:
        for item in factor.inputs:
            outgoing[_key(item)].append(_key(factor.outcome))
            indegree[_key(factor.outcome)] += 1
    queue = deque(node for node, degree in indegree.items() if degree == 0)
    depth = dict.fromkeys(nodes, 0)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for child in outgoing[node]:
            depth[child] = max(depth[child], depth[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if visited != len(nodes):
        raise ValueError("UNSUPPORTED_CYCLE")
    if max(depth.values(), default=0) > maximum_depth:
        raise ValueError("BEA_DEPTH_LIMIT_EXCEEDED")


def _targets(
    field: FieldGeneration,
    factors: tuple[FieldFactor, ...],
    request: RequestProgram,
    x: dict[tuple[str, int], float],
    f: dict[str, float],
) -> tuple[dict[str, float], dict[tuple[str, int], float], dict[str, float]]:
    policy = dict(request.policy)
    multipliers = policy.get("source_multiplier", {})
    factor_target = {
        factor.factor_id: (
            1.0 if factor.operator == "asserts" else min(x[_key(item)] for item in factor.inputs)
        )
        for factor in factors
    }
    grouped: dict[tuple[tuple[str, int], str], list[float]] = defaultdict(list)
    for factor in factors:
        multiplier = float(multipliers.get(factor.source_id, 1.0))
        mass = max(0.0, min(1.0, factor.weight * multiplier * f[factor.factor_id]))
        grouped[(_key(factor.outcome), factor.independent_source_key)].append(mass)
    sources: dict[tuple[str, int], list[float]] = defaultdict(list)
    for (literal, _source), masses in grouped.items():
        sources[literal].append(max(masses))
    atom_target = {
        (atom.atom_id, polarity): 1.0
        - math.prod(1.0 - mass for mass in sources.get((atom.atom_id, polarity), ()))
        for atom in field.atoms
        for polarity in (-1, 1)
    }
    for clamp in request.clamps:
        atom_target[_key(clamp)] = 1.0
    tension = {
        atom.atom_id: min(atom_target[(atom.atom_id, 1)], atom_target[(atom.atom_id, -1)])
        for atom in field.atoms
    }
    return factor_target, atom_target, tension


def _objective(
    field: FieldGeneration,
    factors: tuple[FieldFactor, ...],
    request: RequestProgram,
    x: dict[tuple[str, int], float],
    f: dict[str, float],
    t: dict[str, float],
) -> tuple[float, dict[str, float]]:
    target_f, target_x, target_t = _targets(field, factors, request, x, f)
    factor_terms = {key: (f[key] - target_f[key]) ** 2 for key in f}
    total = sum(factor_terms.values())
    total += sum((x[key] - target_x[key]) ** 2 for key in x)
    total += sum((t[key] - target_t[key]) ** 2 for key in t)
    return total, factor_terms


def _matches(atom, request: RequestProgram) -> tuple[bool, str]:
    target = request.target
    if (
        atom.predicate != target.predicate
        or atom.sort != target.sort
        or len(atom.arguments) != len(target.arguments)
    ):
        return False, ""
    value = ""
    for expected, actual in zip(target.arguments, atom.arguments, strict=True):
        if expected == "?answer":
            value = actual
        elif expected != actual:
            return False, ""
    return True, value


def _candidate_rows(
    field: FieldGeneration,
    factors: tuple[FieldFactor, ...],
    request: RequestProgram,
    x: dict[tuple[str, int], float],
    f: dict[str, float],
    root: BEARoot,
) -> tuple[Candidate, ...]:
    def closure(literal: tuple[str, int]) -> tuple[str, ...]:
        found: set[str] = set()
        pending = [literal]
        while pending:
            target = pending.pop()
            for factor in factors:
                if (
                    _key(factor.outcome) != target
                    or f[factor.factor_id] <= 0
                    or factor.factor_id in found
                ):
                    continue
                found.add(factor.factor_id)
                pending.extend(_key(item) for item in factor.inputs)
        return tuple(sorted(found))

    minimum_sources = int(dict(request.policy).get("minimum_independent_sources", 1))
    rows = []
    for atom in field.atoms:
        match, value = _matches(atom, request)
        if not match:
            continue
        for polarity in (1, -1):
            activation, opposition = x[(atom.atom_id, polarity)], x[(atom.atom_id, -polarity)]
            support = closure((atom.atom_id, polarity))
            immediate = {
                item.factor_id
                for item in factors
                if _key(item.outcome) == (atom.atom_id, polarity) and f[item.factor_id] > 0
            }
            sources = {
                item.independent_source_key for item in factors if item.factor_id in immediate
            }
            if activation < root.activation_threshold or len(sources) < minimum_sources:
                continue
            opposing = closure((atom.atom_id, -polarity))
            answer_value = value or ("true" if polarity > 0 else "false")
            rows.append(
                Candidate(
                    atom.atom_id,
                    polarity,
                    answer_value,
                    activation,
                    opposition,
                    activation - opposition,
                    support,
                    opposing,
                )
            )
    return tuple(
        sorted(
            rows, key=lambda item: (-item.activation, -item.margin, item.atom_id, -item.polarity)
        )
    )


def _disposition(candidates: tuple[Candidate, ...], request: RequestProgram, root: BEARoot):
    if not candidates:
        return "unknown", None
    top = candidates[0]
    if top.opposition >= root.tension_threshold:
        return "tension", top
    margin = float(dict(request.policy).get("alternative_margin", root.alternative_margin))
    competitors = [
        item
        for item in candidates[1:]
        if (item.atom_id, item.polarity) != (top.atom_id, -top.polarity)
    ]
    if competitors and abs(top.activation - competitors[0].activation) <= margin:
        return "alternatives", None
    return "answer", top


def solve(field: FieldGeneration, request: RequestProgram, root: BEARoot) -> EquilibriumCertificate:
    active = tuple(item for item in field.factors if applicable(item, request))
    excluded = tuple(item.factor_id for item in field.factors if item not in active)
    try:
        _check_acyclic(field, active, root.maximum_depth)
    except ValueError as exc:
        return _failure(field, request, root, str(exc).lower(), (str(exc),), active, excluded)
    clamp_keys = {_key(item) for item in request.clamps}
    atom_ids = tuple(item.atom_id for item in field.atoms)
    x = {
        (atom_id, polarity): 1.0 if (atom_id, polarity) in clamp_keys else 0.0
        for atom_id in atom_ids
        for polarity in (-1, 1)
    }
    f = dict.fromkeys((item.factor_id for item in active), 0.0)
    t = dict.fromkeys(atom_ids, 0.0)
    trace: list[EquilibriumStep] = []
    objective, _ = _objective(field, active, request, x, f, t)
    for sweep in range(request.maximum_sweeps):
        target_f, _, _ = _targets(field, active, request, x, f)
        _, proposed_x, proposed_t = _targets(field, active, request, x, target_f)
        proposed_f = target_f
        for key in clamp_keys:
            proposed_x[key] = 1.0
        proposed_objective, _ = _objective(
            field, active, request, proposed_x, proposed_f, proposed_t
        )
        accepted = proposed_objective <= objective + root.objective_tolerance
        if not accepted:
            for fraction in (0.5, 0.25, 0.125, 0.0625):
                trial_x = {key: x[key] + fraction * (proposed_x[key] - x[key]) for key in x}
                trial_f = {key: f[key] + fraction * (proposed_f[key] - f[key]) for key in f}
                trial_t = {key: t[key] + fraction * (proposed_t[key] - t[key]) for key in t}
                trial_objective, _ = _objective(field, active, request, trial_x, trial_f, trial_t)
                if trial_objective <= objective + root.objective_tolerance:
                    proposed_x, proposed_f, proposed_t = trial_x, trial_f, trial_t
                    proposed_objective, accepted = trial_objective, True
                    break
        if not accepted:
            break
        residual = max(
            max((abs(proposed_x[key] - x[key]) for key in x), default=0.0),
            max((abs(proposed_f[key] - f[key]) for key in f), default=0.0),
            max((abs(proposed_t[key] - t[key]) for key in t), default=0.0),
        )
        x, f, t, objective = proposed_x, proposed_f, proposed_t, proposed_objective
        trace.append(EquilibriumStep(sweep, objective, residual, True, digest((x, f, t))))
        if residual <= root.residual_tolerance:
            break
    converged = bool(trace) and trace[-1].residual <= root.residual_tolerance
    candidates = _candidate_rows(field, active, request, x, f, root)
    disposition, selected = (
        _disposition(candidates, request, root) if converged else ("incomplete_equilibrium", None)
    )
    _, factor_terms = _objective(field, active, request, x, f, t)
    target_f, _, _ = _targets(field, active, request, x, f)
    state = LatentState(
        tuple(AtomState(item, x[(item, 1)], x[(item, -1)], t[item]) for item in atom_ids),
        tuple(sorted(f.items())),
    )
    base = EquilibriumCertificate(
        "",
        field.generation_sha256,
        request.request_sha256,
        root.sha256,
        state,
        tuple(
            FactorContribution(key, target_f[key], f[key], factor_terms[key]) for key in sorted(f)
        ),
        objective,
        trace[-1].residual if trace else float("inf"),
        tuple(trace),
        candidates,
        selected,
        disposition,
        disposition == "unknown",
        tuple(item.factor_id for item in active),
        tuple(sorted(excluded)),
        (),
        False,
        (),
    )
    return EquilibriumCertificate(
        digest(base.payload()),
        *tuple(
            getattr(base, name)
            for name in (
                "field_sha256",
                "request_sha256",
                "root_sha256",
                "state",
                "contributions",
                "objective",
                "residual",
                "trajectory",
                "candidates",
                "selected",
                "disposition",
                "null_selected",
                "applicable_factor_ids",
                "excluded_factor_ids",
                "decisive_factor_ids",
                "verified",
                "failure_codes",
            )
        ),
    )


def _failure(field, request, root, disposition, failures, active, excluded):
    state = LatentState(tuple(AtomState(item.atom_id, 0.0, 0.0, 0.0) for item in field.atoms), ())
    base = EquilibriumCertificate(
        "",
        field.generation_sha256,
        request.request_sha256,
        root.sha256,
        state,
        (),
        0.0,
        float("inf"),
        (),
        (),
        None,
        disposition,
        True,
        tuple(item.factor_id for item in active),
        tuple(sorted(excluded)),
        (),
        False,
        tuple(failures),
    )
    return EquilibriumCertificate(
        digest(base.payload()),
        *tuple(
            getattr(base, name)
            for name in (
                "field_sha256",
                "request_sha256",
                "root_sha256",
                "state",
                "contributions",
                "objective",
                "residual",
                "trajectory",
                "candidates",
                "selected",
                "disposition",
                "null_selected",
                "applicable_factor_ids",
                "excluded_factor_ids",
                "decisive_factor_ids",
                "verified",
                "failure_codes",
            )
        ),
    )
