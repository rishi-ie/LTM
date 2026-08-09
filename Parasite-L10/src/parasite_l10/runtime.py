from __future__ import annotations

import hashlib
from collections import defaultdict

from .compiler import compile_question
from .contracts import (
    BenchmarkCertificate,
    BenchmarkEquilibriumResult,
    BenchmarkQuestion,
    EquilibriumStep,
)


def _state_hash(x: dict[str, float], f: dict[str, float]) -> str:
    return hashlib.sha256(
        repr((tuple(sorted(x.items())), tuple(sorted(f.items())))).encode()
    ).hexdigest()


def _target(operation: str, inputs: tuple[float, ...]) -> float:
    if not inputs:
        return 0.0
    if operation == "not":
        return 1.0 - inputs[0]
    if operation == "or":
        return max(inputs)
    if operation == "choice_false":
        return 1.0 - inputs[0]
    return min(inputs)


def solve_graph(graph, *, maximum_sweeps: int = 64) -> BenchmarkEquilibriumResult:
    atoms = {item.atom_id: 0.0 for item in graph.atoms}
    clamps = {
        item.removeprefix("!"): 0.0 if item.startswith("!") else 1.0 for item in graph.prompt_clamps
    }
    atoms.update(clamps)
    factors = {item.factor_id: 0.0 for item in graph.factors}
    trajectory = []
    previous = float("inf")
    for sweep in range(maximum_sweeps):
        factor_target = {
            item.factor_id: _target(item.operation, tuple(atoms[source] for source in item.inputs))
            for item in graph.factors
        }
        incoming: dict[str, list[float]] = defaultdict(list)
        for item in graph.factors:
            incoming[item.outcome].append(factor_target[item.factor_id])
        next_atoms = {key: max(values) for key, values in incoming.items()}
        next_atoms.update(clamps)
        next_atoms = {key: next_atoms.get(key, 0.0) for key in atoms}
        objective = sum((factors[key] - factor_target[key]) ** 2 for key in factors) + sum(
            (atoms[key] - next_atoms[key]) ** 2 for key in atoms
        )
        residual = max(
            [
                max((abs(factor_target[key] - factors[key]) for key in factors), default=0.0),
                max(
                    (
                        next_atoms[key] - atoms[key]
                        if next_atoms[key] >= atoms[key]
                        else atoms[key] - next_atoms[key]
                        for key in atoms
                    ),
                    default=0.0,
                ),
            ]
        )
        # Synchronous DAG propagation can temporarily raise this local residual
        # while a newly activated layer reaches its consumer on the next sweep.
        # The final certificate is authorized only at the zero-residual fixed point.
        factors, atoms, previous = factor_target, next_atoms, objective
        trajectory.append(EquilibriumStep(sweep, objective, residual, _state_hash(atoms, factors)))
        if residual <= 1e-8:
            break
    candidates = []
    for atom_id in graph.candidate_atoms:
        label = next(item.label for item in graph.atoms if item.atom_id == atom_id)
        candidates.append((label.rsplit(":", 1)[-1], atoms[atom_id]))
    candidates.sort(key=lambda item: (-item[1], item[0]))
    converged = bool(trajectory) and trajectory[-1].residual <= 1e-8
    if not converged:
        disposition, selected, alternatives = "incomplete_equilibrium", None, ()
    elif not candidates or candidates[0][1] < 0.999999:
        disposition, selected, alternatives = "unknown", None, ()
    elif len(candidates) > 1 and abs(candidates[0][1] - candidates[1][1]) <= 1e-8:
        disposition, selected, alternatives = (
            "alternatives",
            None,
            tuple(item[0] for item in candidates if item[1] >= candidates[0][1] - 1e-8),
        )
    else:
        disposition, selected, alternatives = "candidate", candidates[0][0], ()
    cert = (
        None
        if selected is None
        else BenchmarkCertificate(
            tuple(sorted(key for key, value in factors.items() if value > 0.0)),
            "runtime-policy",
            hashlib.sha256(
                repr((graph.graph_hash, selected, tuple(sorted(factors.items())))).encode()
            ).hexdigest(),
        )
    )
    return BenchmarkEquilibriumResult(
        graph.question_id,
        disposition,
        selected,
        alternatives,
        tuple(sorted(atoms.items())),
        tuple(sorted(factors.items())),
        tuple(trajectory),
        cert,
        previous,
        trajectory[-1].residual if trajectory else float("inf"),
    )


def solve_question(
    question: BenchmarkQuestion, bodies, policy, *, maximum_sweeps: int = 64
) -> BenchmarkEquilibriumResult:
    graph = compile_question(question, bodies, policy)
    return solve_graph(graph, maximum_sweeps=maximum_sweeps)
