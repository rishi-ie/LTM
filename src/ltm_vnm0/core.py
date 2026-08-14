"""Independent oracle and bounded projected optimizer for layered vector flow."""

from __future__ import annotations

import itertools
from dataclasses import asdict

import numpy as np

from .schemas import FlowProblem, OptimizationStep, OracleCertificate, RuntimeResult


def project_simplex(values: np.ndarray) -> np.ndarray:
    """Euclidean projection onto the probability simplex."""
    vector = np.asarray(values, dtype=np.float64)
    ordered = np.sort(vector)[::-1]
    cssv = np.cumsum(ordered) - 1.0
    indexes = np.nonzero(ordered - cssv / np.arange(1, len(vector) + 1) > 0)[0]
    theta = cssv[indexes[-1]] / float(indexes[-1] + 1)
    return np.maximum(vector - theta, 0.0)


def path_energy(problem: FlowProblem, path: tuple[int, ...]) -> float:
    value = problem.length_cost * len(path)
    value -= problem.prompt_weight * float(problem.start_relevance[path[0]])
    value -= problem.prompt_weight * float(problem.goal_relevance[path[-1]])
    value -= problem.compatibility_weight * sum(
        float(problem.compatibility[left, right]) for left, right in itertools.pairwise(path)
    )
    return float(value)


def _top_two(items: list[tuple[float, tuple[int, ...]]]) -> list[tuple[float, tuple[int, ...]]]:
    ordered = sorted(items, key=lambda item: (item[0], item[1]))
    output: list[tuple[float, tuple[int, ...]]] = []
    for item in ordered:
        if item[1] not in {row[1] for row in output}:
            output.append(item)
        if len(output) == 2:
            break
    return output


def solve_oracle(problem: FlowProblem, epsilon_q: float = 0.0, epsilon_b: float = 0.0) -> OracleCertificate:
    """Exact two-best dynamic program over all paths of length 1..maximum_depth."""
    size = len(problem.start_relevance)
    states = [[(-problem.prompt_weight * float(problem.start_relevance[i]) + problem.length_cost, (i,))]
              for i in range(size)]
    complete: list[tuple[float, tuple[int, ...]]] = []
    for depth in range(1, problem.maximum_depth + 1):
        for end in range(size):
            for cost, path in states[end]:
                complete.append((cost - problem.prompt_weight * float(problem.goal_relevance[end]), path))
        if depth == problem.maximum_depth:
            break
        following: list[list[tuple[float, tuple[int, ...]]]] = []
        for target in range(size):
            candidates = []
            for source in range(size):
                edge = -problem.compatibility_weight * float(problem.compatibility[source, target])
                for cost, path in states[source]:
                    candidates.append((cost + edge + problem.length_cost, (*path, target)))
            following.append(_top_two(candidates))
        states = following
    best = _top_two(complete)
    if len(best) < 2:
        best.append((float("inf"), ()))
    optimum, runner_up = best
    margin = float(runner_up[0] - optimum[0])
    denominator = 2.0 * (problem.prompt_weight + problem.compatibility_weight * problem.maximum_depth)
    radius = max(0.0, margin / denominator - epsilon_q - epsilon_b)
    brute = None
    if size <= 8:
        rows = [
            (path_energy(problem, path), path)
            for depth in range(1, problem.maximum_depth + 1)
            for path in itertools.product(range(size), repeat=depth)
        ]
        brute_rows = _top_two(rows)
        brute = (
            brute_rows[0][1] == best[0][1]
            and abs(brute_rows[0][0] - best[0][0]) <= 1e-12
            and abs(brute_rows[1][0] - best[1][0]) <= 1e-12
        )
    return OracleCertificate(
        problem.problem_id, optimum[1], runner_up[1], optimum[0], runner_up[0], margin, radius, brute
    )


def relaxed_energy(problem: FlowProblem, activations: np.ndarray) -> float:
    value = problem.length_cost * activations.shape[0]
    value -= problem.prompt_weight * float(activations[0] @ problem.start_relevance)
    value -= problem.prompt_weight * float(activations[-1] @ problem.goal_relevance)
    for left, right in itertools.pairwise(activations):
        value -= problem.compatibility_weight * float(left @ problem.compatibility @ right)
    return float(value)


def gradient(problem: FlowProblem, activations: np.ndarray) -> np.ndarray:
    result = np.zeros_like(activations)
    result[0] -= problem.prompt_weight * problem.start_relevance
    result[-1] -= problem.prompt_weight * problem.goal_relevance
    for phase in range(len(activations) - 1):
        result[phase] -= problem.compatibility_weight * problem.compatibility @ activations[phase + 1]
        result[phase + 1] -= problem.compatibility_weight * problem.compatibility.T @ activations[phase]
    return result


def finite_difference(problem: FlowProblem, activations: np.ndarray, delta: float = 1e-6) -> np.ndarray:
    result = np.zeros_like(activations)
    for phase in range(activations.shape[0]):
        for item in range(activations.shape[1]):
            plus = activations.copy(); minus = activations.copy()
            plus[phase, item] += delta; minus[phase, item] -= delta
            result[phase, item] = (relaxed_energy(problem, plus) - relaxed_energy(problem, minus)) / (2 * delta)
    return result


def _initial(problem: FlowProblem, depth: int, restart: int) -> np.ndarray:
    size = len(problem.start_relevance)
    values = np.full((depth, size), 1.0 / size, dtype=np.float64)
    if restart == 1:
        values[0] = project_simplex(problem.start_relevance)
        values[-1] = project_simplex(problem.goal_relevance)
    elif restart == 2:
        values[0] = project_simplex(problem.start_relevance)
        for phase in range(1, depth):
            values[phase] = project_simplex(problem.compatibility.T @ values[phase - 1])
    elif restart == 3:
        values[-1] = project_simplex(problem.goal_relevance)
        for phase in range(depth - 2, -1, -1):
            values[phase] = project_simplex(problem.compatibility @ values[phase + 1])
    return values


def _flows(activations: np.ndarray) -> tuple[tuple[tuple[float, ...], ...], ...]:
    return tuple(
        tuple(tuple(float(value) for value in row) for row in np.outer(left, right))
        for left, right in itertools.pairwise(activations)
    )


def optimize(problem: FlowProblem, settings: dict[str, float | int], acceptance_margin: float) -> RuntimeResult:
    candidates: list[tuple[float, tuple[int, ...], np.ndarray, tuple[OptimizationStep, ...]]] = []
    all_traces: list[OptimizationStep] = []
    for depth in range(1, problem.maximum_depth + 1):
        for restart in range(int(settings["restarts"])):
            values = _initial(problem, depth, restart)
            trace: list[OptimizationStep] = []
            for step in range(1, int(settings["maximum_steps"]) + 1):
                current = relaxed_energy(problem, values)
                direction = gradient(problem, values)
                residual = float(np.linalg.norm(direction))
                rate = float(settings["learning_rate"])
                accepted = False
                for _ in range(int(settings["backtracking_retries"])):
                    proposed = np.stack([project_simplex(row - rate * grad) for row, grad in zip(values, direction, strict=True)])
                    proposal_energy = relaxed_energy(problem, proposed)
                    if proposal_energy <= current + float(settings["accepted_energy_tolerance"]):
                        change = float(np.linalg.norm(proposed - values))
                        values = proposed
                        trace.append(OptimizationStep(depth, restart, step, proposal_energy, change, True, rate))
                        accepted = True
                        if change <= float(settings["convergence_tolerance"]):
                            break
                        break
                    trace.append(OptimizationStep(depth, restart, step, proposal_energy, residual, False, rate))
                    rate *= 0.5
                if not accepted or (trace and trace[-1].residual <= float(settings["convergence_tolerance"])):
                    break
            path = tuple(int(np.argmax(row)) for row in values)
            candidates.append((path_energy(problem, path), path, values, tuple(trace)))
            all_traces.extend(trace)
    candidates.sort(key=lambda item: (item[0], item[1]))
    energy, path, values, _ = candidates[0]
    alternatives = [item[0] for item in candidates[1:] if item[1] != path]
    for phase in range(len(path)):
        for replacement in range(len(problem.start_relevance)):
            if replacement != path[phase]:
                alternative = (*path[:phase], replacement, *path[phase + 1:])
                alternatives.append(path_energy(problem, alternative))
    runner_up_energy = min(alternatives, default=float("inf"))
    margin = float(runner_up_energy - energy)
    accepted = margin >= acceptance_margin
    failures = () if all(not step.accepted or np.isfinite(step.energy) for step in all_traces) else ("NUMERICAL_FAILURE",)
    return RuntimeResult(
        problem.problem_id,
        "candidate" if accepted and not failures else ("quarantine" if failures else "abstain"),
        path if accepted and not failures else (),
        tuple(tuple(float(value) for value in row) for row in values),
        _flows(values),
        energy,
        margin,
        tuple(all_traces),
        failures,
    )


def as_public_result(result: RuntimeResult) -> dict[str, object]:
    return asdict(result)
