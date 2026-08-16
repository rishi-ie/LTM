from __future__ import annotations

import hashlib
import math
from collections import defaultdict, deque
from dataclasses import replace

from .contracts import (
    Atom,
    AtomState,
    CandidateState,
    CompiledReasoningPolicy,
    EquilibriumStep,
    L9Factor,
    L9Result,
    Prompt,
    SignedLiteral,
)
from .policy import values


def _key(literal: SignedLiteral) -> tuple[str, int]:
    return literal.atom_id, literal.polarity


def _applicable(factor: L9Factor, prompt: Prompt) -> bool:
    if factor.reality_key != prompt.reality_key or factor.scope_key not in {"global", prompt.scope_key}:
        return False
    if prompt.valid_at is None:
        return True
    return not ((factor.valid_from is not None and factor.valid_from > prompt.valid_at) or (factor.valid_to is not None and factor.valid_to < prompt.valid_at))


def _depths(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], assumptions: set[tuple[str, int]]) -> dict[tuple[str, int], int]:
    nodes = {(atom.atom_id, polarity) for atom in atoms for polarity in (-1, 1)}
    outgoing: dict[tuple[str, int], list[tuple[str, int]]] = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for factor in factors:
        for literal in factor.input_literals:
            outgoing[_key(literal)].append(_key(factor.outcome_literal))
            indegree[_key(factor.outcome_literal)] += 1
    queue = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    order: list[tuple[str, int]] = []
    while queue:
        node = queue.popleft(); order.append(node)
        for child in outgoing[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if len(order) != len(nodes):
        raise ValueError("CYCLE_UNSUPPORTED")
    depths = dict.fromkeys(nodes, 0)
    for node in order:
        for child in outgoing[node]:
            depths[child] = max(depths[child], depths[node] + 1)
    return depths


def _conjunction(inputs: list[float], mode: object) -> float:
    if not inputs:
        return 0.0
    if mode == "all":
        return min(inputs)
    return sorted(inputs, reverse=True)[min(len(inputs), int(mode["k"])) - 1]


def _target_state(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], x: dict[tuple[str, int], float], f: dict[str, float], prompt: Prompt, policy: CompiledReasoningPolicy, depths: dict[tuple[str, int], int], *, count_only: bool = False, no_authority: bool = False, no_tension: bool = False) -> tuple[dict[str, float], dict[tuple[str, int], float], dict[str, float]]:
    policy_values = values(policy)
    factor_target = {factor.body_id: _conjunction([x[_key(item)] for item in factor.input_literals], policy_values["conjunction_mode"]) for factor in factors}
    grouped: dict[tuple[tuple[str, int], str], list[float]] = defaultdict(list)
    for factor in factors:
        multiplier = float(policy_values["source_multiplier"].get(factor.source_class, policy_values["source_default"]))
        if policy_values.get("required_scope") and factor.scope_key != policy_values["required_scope"]:
            continue
        depth = depths[_key(factor.outcome_literal)]
        path_decay = float(policy_values["path_decay"]) ** depth
        base = 1.0 if count_only else factor.weight
        if no_authority:
            base = factor.confidence * factor.base_weight
        mass = max(0.0, min(1.0, base * multiplier * path_decay * f[factor.body_id]))
        grouped[(_key(factor.outcome_literal), factor.source_key)].append(mass)
    channel_sources: dict[tuple[str, int], list[float]] = defaultdict(list)
    for (literal, _source), masses in grouped.items():
        channel_sources[literal].append(max(masses))
    atom_target = { (atom.atom_id, polarity): 1.0 - math.prod(1.0 - mass for mass in channel_sources.get((atom.atom_id, polarity), ())) for atom in atoms for polarity in (-1, 1) }
    for literal in map(_key, prompt.assumptions):
        atom_target[literal] = 1.0
    tension = {atom.atom_id: 0.0 if no_tension else min(atom_target[(atom.atom_id, 1)], atom_target[(atom.atom_id, -1)]) for atom in atoms}
    return factor_target, atom_target, tension


def _objective(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], x: dict[tuple[str, int], float], f: dict[str, float], prompt: Prompt, policy: CompiledReasoningPolicy, depths: dict[tuple[str, int], int], **options: bool) -> float:
    factor_target, atom_target, tension_target = _target_state(atoms, factors, x, f, prompt, policy, depths, no_authority=bool(options.get("no_authority", False)), count_only=bool(options.get("count_only", False)), no_tension=bool(options.get("no_tension", False)))
    value = sum((f[factor.body_id] - factor_target[factor.body_id]) ** 2 for factor in factors)
    value += sum((x[key] - atom_target[key]) ** 2 for key in x)
    value += sum((min(x[(atom.atom_id, 1)], x[(atom.atom_id, -1)]) - tension_target[atom.atom_id]) ** 2 for atom in atoms)
    value += sum((x[_key(item)] - 1.0) ** 2 for item in prompt.assumptions)
    return value


def _state_hash(x: dict[tuple[str, int], float], f: dict[str, float]) -> str:
    return hashlib.sha256(repr((tuple(sorted(x.items())), tuple(sorted(f.items())))).encode()).hexdigest()


def solve(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], prompt: Prompt, policy: CompiledReasoningPolicy, *, maximum_sweeps: int = 64, no_authority: bool = False, count_only: bool = False, no_tension: bool = False, disable_negative_inputs: bool = False, fixed_state: bool = False) -> L9Result:
    active = tuple(factor for factor in factors if _applicable(factor, prompt))
    if not active:
        raise ValueError("NO_COMPATIBLE_FACTORS")
    if disable_negative_inputs:
        active = tuple(replace(factor, input_literals=tuple(SignedLiteral(item.atom_id, 1) for item in factor.input_literals)) for factor in active)
    assumptions = {_key(item) for item in prompt.assumptions}
    depths = _depths(atoms, active, assumptions)
    x = {(atom.atom_id, polarity): 1.0 if (atom.atom_id, polarity) in assumptions else 0.0 for atom in atoms for polarity in (-1, 1)}
    f = {factor.body_id: 0.0 for factor in active}
    trace: list[EquilibriumStep] = []
    previous_objective = _objective(atoms, active, x, f, prompt, policy, depths, no_authority=no_authority, count_only=count_only, no_tension=no_tension)
    for sweep in range(maximum_sweeps):
        factor_target, atom_target, _tension_target = _target_state(atoms, active, x, f, prompt, policy, depths, no_authority=no_authority, count_only=count_only, no_tension=no_tension)
        if fixed_state:
            proposed_x, proposed_f = dict(x), dict(f)
        else:
            proposed_x, proposed_f = dict(atom_target), dict(factor_target)
        objective = _objective(atoms, active, proposed_x, proposed_f, prompt, policy, depths, no_authority=no_authority, count_only=count_only, no_tension=no_tension)
        if objective > previous_objective + 1e-10:
            accepted = False
            for fraction in (0.5, 0.25, 0.125, 0.0625):
                trial_x = {key: x[key] + fraction * (proposed_x[key] - x[key]) for key in x}
                trial_f = {key: f[key] + fraction * (proposed_f[key] - f[key]) for key in f}
                trial_objective = _objective(atoms, active, trial_x, trial_f, prompt, policy, depths, no_authority=no_authority, count_only=count_only, no_tension=no_tension)
                if trial_objective <= previous_objective + 1e-10:
                    proposed_x, proposed_f, objective, accepted = trial_x, trial_f, trial_objective, True
                    break
            if not accepted:
                break
        residual = max([max((abs(proposed_x[key] - x[key]) for key in x), default=0.0), max((abs(proposed_f[key] - f[key]) for key in f), default=0.0)])
        x, f = proposed_x, proposed_f
        trace.append(EquilibriumStep(sweep, objective, residual, _state_hash(x, f)))
        previous_objective = objective
        if residual <= 1e-8:
            break
    policy_values = values(policy)
    candidates: list[CandidateState] = []
    for atom in atoms:
        if atom.expression != prompt.query_expression or atom.sort != prompt.query_sort:
            continue
        for polarity in (1, -1):
            literal = SignedLiteral(atom.atom_id, polarity)
            activation = x[_key(literal)]
            opposing = x[(atom.atom_id, -polarity)]
            if activation < 0.5:
                continue
            sources = {factor.source_key for factor in active if _key(factor.outcome_literal) == _key(literal) and f[factor.body_id] > 0.0}
            if len(sources) < int(policy_values["minimum_independent_sources"]):
                continue
            candidates.append(CandidateState(literal, activation, opposing, abs(activation - opposing), tuple(sorted(factor.body_id for factor in active if _key(factor.outcome_literal) == _key(literal) and f[factor.body_id] > 0.0)), tuple(sorted(factor.body_id for factor in active if _key(factor.outcome_literal) == (atom.atom_id, -polarity) and f[factor.body_id] > 0.0))))
    candidates.sort(key=lambda item: (-item.activation, item.literal.atom_id, item.literal.polarity))
    converged = bool(trace) and trace[-1].residual <= 1e-8
    if not converged:
        disposition, selected = "incomplete_equilibrium", None
    elif not candidates:
        disposition, selected = "unknown", None
    elif len(candidates) > 1 and abs(candidates[0].activation - candidates[1].activation) <= float(policy_values["alternative_margin"]):
        disposition, selected = "alternatives", None
    else:
        disposition, selected = "candidate", candidates[0].literal
    states = tuple(AtomState(atom.atom_id, x[(atom.atom_id, 1)], x[(atom.atom_id, -1)], min(x[(atom.atom_id, 1)], x[(atom.atom_id, -1)])) for atom in atoms)
    support = tuple(sorted(item.body_id for item in active if item.outcome_literal.polarity == 1 and f[item.body_id] > 0.0))
    opposition = tuple(sorted(item.body_id for item in active if item.outcome_literal.polarity == -1 and f[item.body_id] > 0.0))
    return L9Result(disposition, selected, tuple(candidates), states, tuple(sorted(f.items())), support, opposition, tuple(trace), previous_objective, trace[-1].residual if trace else float("inf"), policy.policy_hash)
