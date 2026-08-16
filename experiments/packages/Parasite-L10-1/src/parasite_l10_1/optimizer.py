from __future__ import annotations

import math
from itertools import permutations

from .compiler import TaskSpec
from .contracts import (
    BenchmarkCertificate,
    BenchmarkEquilibriumResult,
    CategoricalAtomState,
    EquilibriumStep,
    FactorState,
    GlobalEnergyState,
    digest,
)
from .policy import policy_is_complete


def _boolean_value(node: tuple) -> bool:
    if node[0] == "true":
        return True
    if node[0] == "false":
        return False
    if node[0] == "not":
        return not _boolean_value(node[1])
    if node[0] == "and":
        return _boolean_value(node[1]) and _boolean_value(node[2])
    return _boolean_value(node[1]) or _boolean_value(node[2])


def _rank_clause(clause: str, positions: dict[str, int], size: int) -> bool:
    clause = clause.lower().strip()
    names = sorted(positions, key=len, reverse=True)
    def named(fragment: str) -> str | None:
        fragment = fragment.strip(" .")
        for item in names:
            if fragment == item.lower():
                return item
        return None
    relation = re_search_relation(clause, names)
    if relation is not None:
        left, op, right = relation
        return {"<": positions[left] < positions[right], ">": positions[left] > positions[right]}[op]
    match = __import__("re").match(r"(.+?) (?:is|finished) (?:the )?(leftmost|rightmost|cheapest|most expensive|oldest|newest|first|last|second|third|fourth|fifth|sixth|seventh|second-to-last)", clause)
    directional_ordinal = __import__("re").match(r"(.+?) is the (second|third|fourth|fifth|sixth|seventh) from the (left|right)", clause)
    if directional_ordinal:
        subject = named(directional_ordinal.group(1))
        if subject is None:
            return True
        offset = {"second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6}[directional_ordinal.group(2)]
        rank = offset if directional_ordinal.group(3) == "left" else size - 1 - offset
        return positions[subject] == rank
    if not match:
        return True  # narrative sentence, not a formal constraint
    subject, ordinal = named(match.group(1)), match.group(2)
    if subject is None:
        return True
    rank = {"leftmost": 0, "cheapest": 0, "oldest": 0, "first": 0, "rightmost": size - 1, "most expensive": size - 1, "newest": size - 1, "last": size - 1, "second-to-last": size - 2}.get(ordinal)
    if rank is None:
        rank = {"second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6}[ordinal]
    return positions[subject] == rank


def re_search_relation(clause: str, names: list[str]) -> tuple[str, str, str] | None:
    patterns = ((" is to the left of ", "<"), (" is to the right of ", ">"), (" is older than ", "<"), (" is newer than ", ">"), (" is less expensive than ", "<"), (" is more expensive than ", ">"), (" finished above ", "<"), (" finished below ", ">"))
    for separator, op in patterns:
        if separator in clause:
            left, right = clause.split(separator, 1)
            left_name = next((name for name in names if name.lower() == left.strip()), None)
            right_name = next((name for name in names if name.lower() == right.strip(" .")), None)
            if left_name and right_name:
                return left_name, op, right_name
    return None


def _compiled_constraint(clause: str, entities: tuple[str, ...]) -> tuple:
    """Compile one public ordering sentence once before enumerating modes."""
    import re
    text = clause.lower().strip()
    names = [item.lower() for item in entities]
    patterns = ((" is to the left of ", "<"), (" is to the right of ", ">"), (" is older than ", "<"), (" is newer than ", ">"), (" is less expensive than ", "<"), (" is more expensive than ", ">"), (" finished above ", "<"), (" finished below ", ">"))
    for separator, op in patterns:
        if separator in text:
            left, right = text.split(separator, 1)
            if left.strip() in names and right.strip(" .") in names:
                return ("relation", names.index(left.strip()), op, names.index(right.strip(" .")))
    match = re.match(r"(.+?) is the (second|third|fourth|fifth|sixth|seventh) from the (left|right)", text)
    if match and match.group(1).strip() in names:
        return ("rank", names.index(match.group(1).strip()), {"second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6}[match.group(2)], match.group(3))
    match = re.match(r"(.+?) (?:is|finished) (?:the )?(leftmost|rightmost|cheapest|most expensive|oldest|newest|first|last|second|third|fourth|fifth|sixth|seventh|second-to-last)", text)
    if match and match.group(1).strip() in names:
        ordinal = match.group(2)
        rank = {"leftmost": 0, "cheapest": 0, "oldest": 0, "first": 0, "rightmost": -1, "most expensive": -1, "newest": -1, "last": -1, "second-to-last": -2, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6}[ordinal]
        return ("absolute", names.index(match.group(1).strip()), rank)
    return ("narrative",)


def _holds(compiled: tuple, positions: tuple[int, ...], size: int) -> bool:
    if compiled[0] == "narrative":
        return True
    if compiled[0] == "relation":
        return positions[compiled[1]] < positions[compiled[3]] if compiled[2] == "<" else positions[compiled[1]] > positions[compiled[3]]
    if compiled[0] == "rank":
        target = compiled[2] if compiled[3] == "left" else size - 1 - compiled[2]
        return positions[compiled[1]] == target
    target = compiled[2] if compiled[2] >= 0 else size + compiled[2]
    return positions[compiled[1]] == target


def _modes(spec: TaskSpec, policy_complete: bool) -> tuple[list[str], list[float], list[str]]:
    """Return mode labels, bounded compatibility energies, and factor labels.

    The compatibility calculation is globally optimized below; it never places a
    selected answer into the compiler output.
    """
    if spec.family == "boolean":
        truth = _boolean_value(spec.payload[0])
        labels = [
            next((label for label, value in spec.options if value.lower() == "true"), "True"),
            next((label for label, value in spec.options if value.lower() == "false"), "False"),
        ]
        energies = [0.0 if value == truth and policy_complete else 1.0 for value in (True, False)]
        return labels, energies, ["truth_table", "policy_grouping"]
    if spec.family == "tracking":
        pairs, events, person = spec.payload
        labels = [label for label, _ in spec.options]
        if not policy_complete:
            return labels, [0.0] * len(labels), ["assignment", "policy_sequence"]
        values = dict(pairs)
        for left, right in events:
            values[left], values[right] = values[right], values[left]
        final = values[person].strip().removeprefix("a ")
        energies = [0.0 if value.strip().removeprefix("a ") == final else 1.0 for _, value in spec.options]
        return labels, energies, ["assignment", "swap", "persistence", "policy_sequence"]
    entities, clauses = spec.payload
    all_modes = list(permutations(entities))
    labels = [label for label, _ in spec.options]
    if not policy_complete:
        return labels, [0.0] * len(labels), ["ordering", "policy_joint_constraints"]
    compiled = [_compiled_constraint(clause, entities) for clause in clauses]
    option_constraints = [_compiled_constraint(option, entities) for _, option in spec.options]
    legal: list[tuple[str, ...]] = []
    for ordering in all_modes:
        positions = tuple(ordering.index(entity) for entity in entities)
        if all(_holds(item, positions, len(ordering)) for item in compiled):
            legal.append(ordering)
    # Evaluate each legal world once, then reduce its compatibility into every
    # public answer channel.  This is the same global factor table, without a
    # redundant full permutation traversal per answer option.
    option_costs: list[list[int]] = [[] for _ in spec.options]
    for ordering in all_modes:
        positions = tuple(ordering.index(entity) for entity in entities)
        violations = sum(not _holds(item, positions, len(ordering)) for item in compiled)
        for index, option in enumerate(option_constraints):
            if _holds(option, positions, len(ordering)):
                option_costs[index].append(violations)
    energies = [float(min(costs, default=len(clauses)) + (0 if legal else 1)) for costs in option_costs]
    return labels, energies, [f"constraint:{index}" for index in range(len(clauses))]


def _softmax(energies: list[float], temperature: float = 0.01) -> list[float]:
    low = min(energies)
    raw = [math.exp(-(value - low) / temperature) for value in energies]
    total = sum(raw)
    return [value / total for value in raw]


def _objective(q: list[float], energies: list[float], temperature: float = 0.01) -> float:
    entropy = sum(value * math.log(max(value, 1e-300)) for value in q)
    return sum(weight * energy for weight, energy in zip(q, energies)) + temperature * entropy


def _state(labels: list[str], q: list[float], energies: list[float], factor_labels: list[str], residual: float) -> GlobalEnergyState:
    factors = tuple(FactorState(label, sum(q) if min(energies) == 0 else 0.0, min(energies)) for label in factor_labels)
    candidates = tuple(zip(labels, q))
    atom = CategoricalAtomState("answer", tuple(labels), tuple(q), 0.0)
    state_hash = digest((atom, factors, candidates, _objective(q, energies), residual))
    return GlobalEnergyState((atom,), factors, candidates, _objective(q, energies), residual, state_hash)


def solve_spec(spec: TaskSpec, policy, *, has_knowledge: bool, maximum_iterations: int = 512) -> BenchmarkEquilibriumResult:
    policy_complete = has_knowledge and policy_is_complete(policy, spec.family)
    if policy is not None and policy.family != spec.family and policy.instructions:
        policy_complete = False
    labels, energies, factor_labels = _modes(spec, policy_complete)
    if not has_knowledge:
        energies = [0.0] * len(labels)
    q = [1.0 / len(labels)] * len(labels)
    optimum = _softmax(energies)
    trajectory: list[EquilibriumStep] = []
    previous = _objective(q, energies)
    for iteration in range(maximum_iterations):
        step = 1.0
        accepted = False
        while step >= 2 ** -20:
            proposal = [(1 - step) * old + step * target for old, target in zip(q, optimum)]
            current = _objective(proposal, energies)
            if current <= previous + 1e-15:
                accepted = True
                break
            step /= 2
        if not accepted:
            return BenchmarkEquilibriumResult(spec.graph_hash, "incomplete_equilibrium", None, (), _state(labels, q, energies, factor_labels, float("inf")), tuple(trajectory), None, ("armijo_rejected",))
        delta = max(abs(left - right) for left, right in zip(q, proposal))
        residual = max(delta, abs(current - previous))
        q, previous = proposal, current
        state = _state(labels, q, energies, factor_labels, residual)
        trajectory.append(EquilibriumStep(iteration, current, residual, step, state.state_hash))
        if residual <= 1e-12:
            break
    state = _state(labels, q, energies, factor_labels, trajectory[-1].residual if trajectory else 0.0)
    top = max(q)
    winners = tuple(label for label, value in zip(labels, q) if abs(value - top) <= 1e-10)
    if not policy_complete or top < 0.999999:
        disposition, selected, alternatives = "unknown", None, ()
    elif len(winners) != 1:
        disposition, selected, alternatives = "alternatives", None, winners
    else:
        disposition, selected, alternatives = "candidate", winners[0], ()
    cert = None if selected is None else BenchmarkCertificate(tuple(factor_labels), policy.policy_hash, digest((spec.graph_hash, selected, state.state_hash)))
    return BenchmarkEquilibriumResult(spec.graph_hash, disposition, selected, alternatives, state, tuple(trajectory), cert)
