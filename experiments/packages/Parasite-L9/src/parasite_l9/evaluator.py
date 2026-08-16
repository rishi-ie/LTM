"""Independent L9 oracle; this module never imports the runtime optimizer."""

from __future__ import annotations

import math
from collections import defaultdict, deque

from .contracts import Atom, CompiledReasoningPolicy, L9Factor, L9Result, Prompt, SignedLiteral


def _policy_values(policy: CompiledReasoningPolicy) -> dict[str, object]:
    """Independent interpretation of the frozen policy opcodes."""
    result: dict[str, object] = {
        "source_multiplier": {},
        "source_default": 1.0,
        "path_decay": 1.0,
        "conjunction_mode": "all",
        "alternative_margin": 0.1,
        "minimum_independent_sources": 1,
        "ignore_expired": False,
    }
    for instruction in policy.instructions:
        if instruction.opcode == "source_multiplier":
            source_class = str(instruction.value["class"])
            factor = float(instruction.value["factor"])
            result["source_multiplier"][source_class] = factor
            result["source_default"] = min(1.0, 1.0 / max(1.0, factor))
        else:
            result[instruction.opcode] = instruction.value
    return result


def _key(literal: SignedLiteral) -> tuple[str, int]:
    return literal.atom_id, literal.polarity


def _depths(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...]) -> dict[tuple[str, int], int]:
    nodes = {(atom.atom_id, polarity) for atom in atoms for polarity in (-1, 1)}
    outgoing = defaultdict(list); indegree = dict.fromkeys(nodes, 0)
    for factor in factors:
        for item in factor.input_literals:
            outgoing[_key(item)].append(_key(factor.outcome_literal)); indegree[_key(factor.outcome_literal)] += 1
    queue = deque(node for node, degree in indegree.items() if degree == 0); order = []
    while queue:
        node = queue.popleft(); order.append(node)
        for child in outgoing[node]:
            indegree[child] -= 1
            if indegree[child] == 0: queue.append(child)
    if len(order) != len(nodes): raise ValueError("CYCLE_UNSUPPORTED")
    depths = dict.fromkeys(nodes, 0)
    for node in order:
        for child in outgoing[node]: depths[child] = max(depths[child], depths[node] + 1)
    return depths


def _applicable(factor: L9Factor, prompt: Prompt, options: dict[str, object]) -> bool:
    if factor.reality_key != prompt.reality_key or factor.scope_key not in {"global", prompt.scope_key}:
        return False
    if prompt.valid_at is not None and (
        (factor.valid_from is not None and factor.valid_from > prompt.valid_at)
        or (factor.valid_to is not None and factor.valid_to < prompt.valid_at)
    ):
        return False
    return not (options.get("ignore_expired") and prompt.valid_at is not None and factor.valid_to is not None and factor.valid_to < prompt.valid_at)


def _objective(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], x: dict[tuple[str, int], float], f: dict[str, float], prompt: Prompt, policy: CompiledReasoningPolicy, depths: dict[tuple[str, int], int]) -> float:
    options = _policy_values(policy)
    target_f = {factor.body_id: (min(x[_key(item)] for item in factor.input_literals) if options["conjunction_mode"] == "all" else sorted((x[_key(item)] for item in factor.input_literals), reverse=True)[min(len(factor.input_literals), int(options["conjunction_mode"]["k"])) - 1]) for factor in factors}
    grouped = defaultdict(list)
    for factor in factors:
        multiplier = float(options["source_multiplier"].get(factor.source_class, options["source_default"]))
        mass = min(1.0, factor.weight * multiplier * float(options["path_decay"]) ** depths[_key(factor.outcome_literal)] * f[factor.body_id])
        grouped[(_key(factor.outcome_literal), factor.source_key)].append(mass)
    channel = defaultdict(list)
    for (literal, _source), masses in grouped.items():
        channel[literal].append(max(masses))
    target_x = { (atom.atom_id, polarity): 1.0 - math.prod(1.0 - mass for mass in channel.get((atom.atom_id, polarity), ())) for atom in atoms for polarity in (-1, 1) }
    for assumption in prompt.assumptions:
        target_x[_key(assumption)] = 1.0
    target_t = {atom.atom_id: min(target_x[(atom.atom_id, 1)], target_x[(atom.atom_id, -1)]) for atom in atoms}
    value = sum((f[factor.body_id] - target_f[factor.body_id]) ** 2 for factor in factors)
    value += sum((x[key] - target_x[key]) ** 2 for key in x)
    value += sum((min(x[(atom.atom_id, 1)], x[(atom.atom_id, -1)]) - target_t[atom.atom_id]) ** 2 for atom in atoms)
    value += sum((x[_key(item)] - 1.0) ** 2 for item in prompt.assumptions)
    return value


def solve_reference(atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], prompt: Prompt, policy: CompiledReasoningPolicy) -> dict[str, object]:
    options = _policy_values(policy)
    active = tuple(factor for factor in factors if _applicable(factor, prompt, options))
    depths = _depths(atoms, active)
    x = {(atom.atom_id, polarity): 1.0 if (atom.atom_id, polarity) in {_key(item) for item in prompt.assumptions} else 0.0 for atom in atoms for polarity in (-1, 1)}
    f = dict.fromkeys((factor.body_id for factor in active), 0.0)
    for _ in range(64):
        targets = {factor.body_id: (min(x[_key(item)] for item in factor.input_literals) if options["conjunction_mode"] == "all" else sorted((x[_key(item)] for item in factor.input_literals), reverse=True)[min(len(factor.input_literals), int(options["conjunction_mode"]["k"])) - 1]) for factor in active}
        grouped = defaultdict(list)
        for factor in active:
            multiplier = float(options["source_multiplier"].get(factor.source_class, options["source_default"])); mass = min(1.0, factor.weight * multiplier * float(options["path_decay"]) ** depths[_key(factor.outcome_literal)] * f[factor.body_id])
            grouped[(_key(factor.outcome_literal), factor.source_key)].append(mass)
        channel = defaultdict(list)
        for (literal, _source), masses in grouped.items(): channel[literal].append(max(masses))
        new_x = {(atom.atom_id, polarity): 1.0 - math.prod(1.0 - mass for mass in channel.get((atom.atom_id, polarity), ())) for atom in atoms for polarity in (-1, 1)}
        for assumption in prompt.assumptions: new_x[_key(assumption)] = 1.0
        if max((abs(new_x[key] - x[key]) for key in x), default=0.0) <= 1e-8 and max((abs(targets[key] - f[key]) for key in f), default=0.0) <= 1e-8:
            x, f = new_x, targets; break
        x, f = new_x, targets
    candidates = []
    for atom in atoms:
        if atom.expression != prompt.query_expression: continue
        for polarity in (1, -1):
            activation = x[(atom.atom_id, polarity)]
            if activation >= 0.5:
                candidates.append((SignedLiteral(atom.atom_id, polarity), activation, x[(atom.atom_id, -polarity)]))
    candidates.sort(key=lambda row: (-row[1], row[0].atom_id, row[0].polarity))
    if not candidates: disposition, selected = "unknown", None
    elif len(candidates) > 1 and abs(candidates[0][1] - candidates[1][1]) <= float(options["alternative_margin"]): disposition, selected = "alternatives", None
    else: disposition, selected = "candidate", candidates[0][0]
    return {"disposition": disposition, "selected_literal": selected, "positive": {key: value for key, value in x.items() if key[1] == 1}, "negative": {key: value for key, value in x.items() if key[1] == -1}, "factors": f, "objective": _objective(atoms, active, x, f, prompt, policy, depths)}


def verify_result(result: L9Result, atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], prompt: Prompt, policy: CompiledReasoningPolicy) -> dict[str, object]:
    expected = solve_reference(atoms, factors, prompt, policy)
    actual = { (state.atom_id, 1): state.positive for state in result.atom_states } | { (state.atom_id, -1): state.negative for state in result.atom_states }
    state_match = all(abs(actual[key] - value) <= 1e-7 for key, value in {**expected["positive"], **expected["negative"]}.items())
    factor_match = all(abs(dict(result.factor_activations).get(key, -1.0) - value) <= 1e-7 for key, value in expected["factors"].items())
    objective_match = abs(result.objective - expected["objective"]) <= 1e-10
    return {"verified": state_match and factor_match and objective_match and result.disposition == expected["disposition"] and result.selected_literal == expected["selected_literal"], "state_match": state_match, "factor_match": factor_match, "objective_match": objective_match, "expected_disposition": expected["disposition"], "expected_selected": expected["selected_literal"]}
