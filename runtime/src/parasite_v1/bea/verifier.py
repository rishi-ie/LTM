"""Independent fixed-point replay for v19 certificates.

This module deliberately does not import the runtime solver.
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import replace

from ..contracts import digest
from .contracts import BEARoot, Candidate, EquilibriumCertificate, FieldGeneration, RequestProgram


def _key(literal) -> tuple[str, int]:
    return literal.atom_id, literal.polarity


def _applicable(factor, request) -> bool:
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


def _acyclic(field, factors, maximum_depth):
    nodes = {(atom.atom_id, polarity) for atom in field.atoms for polarity in (-1, 1)}
    outgoing = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for factor in factors:
        for literal in factor.inputs:
            outgoing[_key(literal)].append(_key(factor.outcome))
            indegree[_key(factor.outcome)] += 1
    queue = deque(node for node, degree in indegree.items() if degree == 0)
    depth = dict.fromkeys(nodes, 0)
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child in outgoing[node]:
            depth[child] = max(depth[child], depth[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(nodes):
        raise ValueError("UNSUPPORTED_CYCLE")
    if max(depth.values(), default=0) > maximum_depth:
        raise ValueError("BEA_DEPTH_LIMIT_EXCEEDED")


def _targets(field, factors, request, x, f):
    multipliers = dict(request.policy).get("source_multiplier", {})
    target_f = {
        item.factor_id: 1.0
        if item.operator == "asserts"
        else min(x[_key(literal)] for literal in item.inputs)
        for item in factors
    }
    grouped = defaultdict(list)
    for item in factors:
        mass = min(
            1.0,
            max(0.0, item.weight * float(multipliers.get(item.source_id, 1.0)) * f[item.factor_id]),
        )
        grouped[(_key(item.outcome), item.independent_source_key)].append(mass)
    channel = defaultdict(list)
    for (literal, _source), masses in grouped.items():
        channel[literal].append(max(masses))
    target_x = {
        (atom.atom_id, polarity): 1.0
        - math.prod(1.0 - mass for mass in channel.get((atom.atom_id, polarity), ()))
        for atom in field.atoms
        for polarity in (-1, 1)
    }
    for clamp in request.clamps:
        target_x[_key(clamp)] = 1.0
    target_t = {
        atom.atom_id: min(target_x[(atom.atom_id, 1)], target_x[(atom.atom_id, -1)])
        for atom in field.atoms
    }
    return target_f, target_x, target_t


def _reference(field, request, root, removed=frozenset()):
    factors = tuple(
        item
        for item in field.factors
        if item.factor_id not in removed and _applicable(item, request)
    )
    _acyclic(field, factors, root.maximum_depth)
    clamps = {_key(item) for item in request.clamps}
    x = {
        (atom.atom_id, polarity): 1.0 if (atom.atom_id, polarity) in clamps else 0.0
        for atom in field.atoms
        for polarity in (-1, 1)
    }
    f = dict.fromkeys((item.factor_id for item in factors), 0.0)
    t = dict.fromkeys((item.atom_id for item in field.atoms), 0.0)
    for _ in range(request.maximum_sweeps):
        next_f, _, _ = _targets(field, factors, request, x, f)
        _, next_x, next_t = _targets(field, factors, request, x, next_f)
        residual = max(
            max((abs(next_x[key] - x[key]) for key in x), default=0.0),
            max((abs(next_f[key] - f[key]) for key in f), default=0.0),
            max((abs(next_t[key] - t[key]) for key in t), default=0.0),
        )
        x, f, t = next_x, next_f, next_t
        if residual <= root.residual_tolerance:
            break
    target_f, target_x, target_t = _targets(field, factors, request, x, f)
    objective = sum((f[key] - target_f[key]) ** 2 for key in f)
    objective += sum((x[key] - target_x[key]) ** 2 for key in x)
    objective += sum((t[key] - target_t[key]) ** 2 for key in t)
    candidates = _candidates(field, factors, request, root, x, f)
    disposition, selected = _disposition(candidates, request, root)
    return factors, x, f, t, objective, residual, candidates, disposition, selected


def _matches(atom, target):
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


def _candidates(field, factors, request, root, x, f):
    def closure(literal):
        found, pending = set(), [literal]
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

    minimum = int(dict(request.policy).get("minimum_independent_sources", 1))
    rows = []
    for atom in field.atoms:
        matches, value = _matches(atom, request.target)
        if not matches:
            continue
        for polarity in (1, -1):
            activation, opposition = x[(atom.atom_id, polarity)], x[(atom.atom_id, -polarity)]
            support = closure((atom.atom_id, polarity))
            immediate = {
                item.factor_id
                for item in factors
                if _key(item.outcome) == (atom.atom_id, polarity) and f[item.factor_id] > 0
            }
            if (
                activation < root.activation_threshold
                or len(
                    {item.independent_source_key for item in factors if item.factor_id in immediate}
                )
                < minimum
            ):
                continue
            opposing = closure((atom.atom_id, -polarity))
            rows.append(
                Candidate(
                    atom.atom_id,
                    polarity,
                    value or ("true" if polarity > 0 else "false"),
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


def _disposition(candidates, request, root):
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


def verify(
    field: FieldGeneration, request: RequestProgram, root: BEARoot, proposed: EquilibriumCertificate
) -> EquilibriumCertificate:
    failures = []
    if digest(field.payload()) != field.generation_sha256:
        failures.append("GENERATION_HASH_MISMATCH")
    if digest(request.payload()) != request.request_sha256:
        failures.append("REQUEST_HASH_MISMATCH")
    if (proposed.field_sha256, proposed.request_sha256, proposed.root_sha256) != (
        field.generation_sha256,
        request.request_sha256,
        root.sha256,
    ):
        failures.append("CERTIFICATE_IDENTITY_MISMATCH")
    decisive: list[str] = []
    try:
        factors, x, f, t, objective, _residual, candidates, disposition, selected = _reference(
            field, request, root
        )
        states = {item.atom_id: item for item in proposed.state.atom_states}
        if set(states) != {item.atom_id for item in field.atoms}:
            failures.append("STATE_COVERAGE_MISMATCH")
        elif any(
            abs(states[item.atom_id].positive - x[(item.atom_id, 1)]) > 1e-10
            or abs(states[item.atom_id].negative - x[(item.atom_id, -1)]) > 1e-10
            or abs(states[item.atom_id].tension - t[item.atom_id]) > 1e-10
            for item in field.atoms
        ):
            failures.append("STATE_REPLAY_MISMATCH")
        if any(
            abs(dict(proposed.state.factor_activations).get(key, -1.0) - value) > 1e-10
            for key, value in f.items()
        ):
            failures.append("FACTOR_REPLAY_MISMATCH")
        if (
            abs(proposed.objective - objective) > 1e-10
            or proposed.disposition != disposition
            or proposed.candidates != candidates
            or proposed.selected != selected
        ):
            failures.append("OUTCOME_REPLAY_MISMATCH")
        if tuple(item.factor_id for item in factors) != proposed.applicable_factor_ids:
            failures.append("APPLICABILITY_MISMATCH")
        if any(
            next_step.objective > step.objective + root.objective_tolerance
            for step, next_step in zip(proposed.trajectory, proposed.trajectory[1:])
        ):
            failures.append("OBJECTIVE_INCREASE")
        provenance_ids = {item.provenance_id for item in field.provenance}
        if any(item.provenance_id not in provenance_ids for item in factors):
            failures.append("PROVENANCE_MISSING")
        if not failures and proposed.selected is not None:
            baseline = (
                disposition,
                None if selected is None else (selected.atom_id, selected.polarity),
            )
            for factor_id in sorted(
                {*proposed.selected.supporting_factor_ids, *proposed.selected.opposing_factor_ids}
            ):
                replay = _reference(field, request, root, frozenset({factor_id}))
                changed = (
                    replay[7],
                    None if replay[8] is None else (replay[8].atom_id, replay[8].polarity),
                )
                if changed != baseline:
                    decisive.append(factor_id)
    except ValueError as exc:
        expected = str(exc).lower()
        if proposed.disposition != expected or str(exc) not in proposed.failure_codes:
            failures.append("FAILURE_DISPOSITION_MISMATCH")
    verified = not failures
    disposition = proposed.disposition if verified else "quarantine"
    updated = replace(
        proposed,
        certificate_sha256="",
        decisive_factor_ids=tuple(decisive),
        verified=verified,
        disposition=disposition,
        failure_codes=proposed.failure_codes if verified else tuple(failures),
    )
    return replace(updated, certificate_sha256=digest(updated.payload()))
