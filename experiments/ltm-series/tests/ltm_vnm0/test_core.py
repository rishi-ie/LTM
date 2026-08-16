from __future__ import annotations

import itertools

import numpy as np

from ltm_vnm0.core import (
    finite_difference,
    gradient,
    optimize,
    path_energy,
    project_simplex,
    solve_oracle,
)
from ltm_vnm0.schemas import FlowProblem

SETTINGS = {
    "maximum_steps": 48,
    "learning_rate": .5,
    "backtracking_retries": 8,
    "convergence_tolerance": 1e-7,
    "accepted_energy_tolerance": 1e-10,
    "restarts": 4,
}


def problem(size: int = 4) -> FlowProblem:
    compatibility = np.full((size, size), -.5)
    for index in range(size - 1):
        compatibility[index, index + 1] = 1.0
    start = np.zeros(size); start[0] = 1.0
    goal = np.zeros(size); goal[2] = 1.0
    return FlowProblem("case", start, goal, compatibility, 4)


def test_simplex_projection_and_flow_conservation() -> None:
    projected = project_simplex(np.array((2.0, -1.0, .5)))
    assert np.all(projected >= 0)
    assert abs(float(projected.sum()) - 1.0) < 1e-12
    result = optimize(problem(), SETTINGS, .05)
    for flow in result.transition_flows:
        values = np.asarray(flow)
        assert abs(float(values.sum()) - 1.0) < 1e-8


def test_oracle_matches_independent_brute_force() -> None:
    item = problem()
    oracle = solve_oracle(item)
    brute = min(
        (path_energy(item, path), path)
        for depth in range(1, item.maximum_depth + 1)
        for path in itertools.product(range(len(item.start_relevance)), repeat=depth)
    )
    assert oracle.brute_force_agreement is True
    assert abs(oracle.optimum_energy - brute[0]) < 1e-12
    assert oracle.optimum_path == brute[1]
    assert oracle.optimum_path == (0, 1, 2)


def test_analytic_gradient_matches_finite_difference() -> None:
    item = problem()
    values = np.full((3, 4), .25)
    assert np.max(np.abs(gradient(item, values) - finite_difference(item, values))) < 1e-6


def test_projected_optimizer_recovers_oracle_without_energy_increases() -> None:
    item = problem()
    oracle = solve_oracle(item)
    result = optimize(item, SETTINGS, .05)
    assert result.selected_path == oracle.optimum_path
    for previous, current in zip(result.trace, result.trace[1:], strict=False):
        if previous.depth == current.depth and previous.restart == current.restart and current.accepted:
            assert current.energy <= previous.energy + 1e-10
