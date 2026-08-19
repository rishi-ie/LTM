"""Parasite-independent signed fixed-point oracle."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Any


def _literal(value: dict[str, Any]) -> tuple[str, int]:
    return value["atom_id"], int(value["polarity"])


def _acyclic(field: dict[str, Any], factors: list[dict[str, Any]], maximum_depth: int) -> int:
    nodes = {(atom["atom_id"], polarity) for atom in field["atoms"] for polarity in (-1, 1)}
    outgoing: dict[tuple[str, int], list[tuple[str, int]]] = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for factor in factors:
        for item in factor["inputs"]:
            outgoing[_literal(item)].append(_literal(factor["outcome"]))
            indegree[_literal(factor["outcome"])] += 1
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
    result = max(depth.values(), default=0)
    if result > maximum_depth:
        raise ValueError("BEA_DEPTH_LIMIT_EXCEEDED")
    return result


def state(field: dict[str, Any], maximum_sweeps: int = 64) -> dict[str, Any]:
    factors = list(field["factors"])
    _acyclic(field, factors, 8)
    atom_ids = [item["atom_id"] for item in field["atoms"]]
    x = {(atom, polarity): 0.0 for atom in atom_ids for polarity in (-1, 1)}
    f = {item["factor_id"]: 0.0 for item in factors}
    t = dict.fromkeys(atom_ids, 0.0)

    def targets(current_x, current_f):
        target_f = {
            item["factor_id"]: (
                1.0
                if item["operator"] == "asserts"
                else min(current_x[_literal(literal)] for literal in item["inputs"])
            )
            for item in factors
        }
        grouped = defaultdict(list)
        for item in factors:
            weight = min(
                1.0,
                float(item["authority"])
                * float(item["confidence"])
                * float(item["base_weight"]),
            )
            grouped[(_literal(item["outcome"]), item["independent_source_key"])].append(
                weight * current_f[item["factor_id"]]
            )
        channels = defaultdict(list)
        for (literal, _group), masses in grouped.items():
            channels[literal].append(max(masses))
        target_x = {
            (atom, polarity): 1.0
            - math.prod(1.0 - mass for mass in channels.get((atom, polarity), ()))
            for atom in atom_ids
            for polarity in (-1, 1)
        }
        target_t = {
            atom: min(target_x[(atom, 1)], target_x[(atom, -1)]) for atom in atom_ids
        }
        return target_f, target_x, target_t

    residual = math.inf
    sweeps = 0
    for sweep in range(maximum_sweeps):
        next_f, _, _ = targets(x, f)
        _, next_x, next_t = targets(x, next_f)
        residual = max(
            max((abs(next_x[key] - x[key]) for key in x), default=0.0),
            max((abs(next_f[key] - f[key]) for key in f), default=0.0),
            max((abs(next_t[key] - t[key]) for key in t), default=0.0),
        )
        x, f, t = next_x, next_f, next_t
        sweeps = sweep + 1
        if residual <= 1e-8:
            break
    return {
        "atoms": tuple(
            sorted((atom, x[(atom, 1)], x[(atom, -1)], t[atom]) for atom in atom_ids)
        ),
        "factors": tuple(sorted(f.items())),
        "residual": residual,
        "sweeps": sweeps,
    }


def verify_certificate(field: dict[str, Any], certificate: dict[str, Any]) -> tuple[bool, tuple[str, ...]]:
    expected = state(field)
    failures = []
    actual_atoms = tuple(
        sorted(
            (
                row["atom_id"],
                float(row["positive"]),
                float(row["negative"]),
                float(row["tension"]),
            )
            for row in certificate["state"]["atom_states"]
        )
    )
    actual_factors = tuple(
        sorted((key, float(value)) for key, value in certificate["state"]["factor_activations"])
    )
    if len(expected["atoms"]) != len(actual_atoms) or any(
        abs(left - right) > 1e-10
        for expected_row, actual_row in zip(expected["atoms"], actual_atoms)
        for left, right in zip(expected_row[1:], actual_row[1:], strict=True)
    ) or tuple(row[0] for row in expected["atoms"]) != tuple(row[0] for row in actual_atoms):
        failures.append("ORACLE_ATOM_STATE_MISMATCH")
    if len(expected["factors"]) != len(actual_factors) or any(
        key_a != key_b or abs(value_a - value_b) > 1e-10
        for (key_a, value_a), (key_b, value_b) in zip(
            expected["factors"], actual_factors
        )
    ):
        failures.append("ORACLE_FACTOR_STATE_MISMATCH")
    return not failures, tuple(failures)
