"""Task-local fixed-law program equilibrium; no learned state or weights."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .dsl import TransformProgram, enumerate_programs, execute
from .grid import parse_grid
from .prior import manifest


@dataclass(frozen=True, slots=True)
class ProgramModeState:
    program_id: str; demonstration_satisfaction: float; complexity_penalty: float; activation: float; residual: float

@dataclass(frozen=True, slots=True)
class ArcEquilibriumResult:
    disposition: str; programs: tuple[TransformProgram, ...]; modes: tuple[ProgramModeState, ...]
    prior_field_hash: str; task_state_hash: str; candidates_explored: int


def solve_task(task: dict, *, maximum_program_length: int = 6, maximum_candidates: int = 5000, modes: int = 64, use_prior: bool = True) -> ArcEquilibriumResult:
    demonstrations = tuple((parse_grid(row["input"]), parse_grid(row["output"])) for row in task["train"])
    programs = enumerate_programs(maximum_program_length if use_prior else 1, maximum_candidates if use_prior else 1, demonstrations)
    if not use_prior: programs = tuple(program for program in programs if program.operations == ("identity",))
    states: list[tuple[float, int, TransformProgram]] = []
    for program in programs:
        matches = sum(execute(program, source) == target for source, target in demonstrations)
        satisfaction = matches / len(demonstrations); residual = 1.0 - satisfaction
        # Fixed energy: exact demonstration mismatch first, then simplicity.
        energy = residual + .001 * program.complexity
        states.append((energy, program.complexity, program))
    states.sort(key=lambda row: (row[0], row[1], row[2].program_id))
    exact = [program for _energy, _complexity, program in states if all(execute(program, source) == target for source, target in demonstrations)][:2]
    selected = tuple(exact)
    mode_rows = tuple(ProgramModeState(program.program_id, 1.0 - energy + .001 * program.complexity, .001 * program.complexity, max(0.0, 1.0 - energy), 1.0 - (1.0 - energy + .001 * program.complexity)) for energy, _complexity, program in states[:modes])
    payload = {"prior": manifest()["prior_field_hash"], "programs": [program.program_id for program in selected], "modes": [(mode.program_id, mode.activation) for mode in mode_rows]}
    return ArcEquilibriumResult("candidate" if selected else "unknown", selected, mode_rows, manifest()["prior_field_hash"], hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), len(programs))


def predict(result: ArcEquilibriumResult, inputs: list[object]) -> list[list[list[list[int]]]]:
    return [[[list(row) for row in execute(program, parse_grid(grid))] for program in result.programs] for grid in inputs]
