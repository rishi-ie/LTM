"""Fixed candidate-energy selection with policy-stage handoff records."""

from __future__ import annotations

from dataclasses import dataclass

from .contracts import CompiledArcPolicy, digest
from .dsl import TransformProgram, enumerate_programs, execute
from .grid import compile_grid, parse_grid
from .prior import manifest


@dataclass(frozen=True, slots=True)
class ArcResult:
    disposition: str
    programs: tuple[TransformProgram, ...]
    handoffs: tuple[dict, ...]
    prior_field_hash: str
    task_state_hash: str
    candidates_explored: int


def solve_task(task: dict, *, expanded: bool, policy: CompiledArcPolicy | None, maximum_candidates: int = 200, maximum_length: int = 8) -> ArcResult:
    demonstrations = tuple((parse_grid(item["input"]), parse_grid(item["output"])) for item in task["train"])
    stages = policy.stages if policy else ()
    handoffs = [{"stage": "observe", "hash": digest([compile_grid(item["input"]).provenance_hash for item in task["train"]])}]
    for stage in stages:
        handoffs.append({"stage": stage, "hash": digest({"stage": stage, "prior": manifest(expanded)["prior_field_hash"]})})
    programs = enumerate_programs(maximum_length if expanded else 6, maximum_candidates, demonstrations, expanded=expanded, policy_stages=stages)
    ranked: list[tuple[float, TransformProgram]] = []
    for program in programs:
        matches = sum(execute(program, source) == target for source, target in demonstrations)
        error = 1.0 - matches / len(demonstrations)
        ranked.append((error + .001 * program.complexity, program))
    ranked.sort(key=lambda item: (item[0], item[1].complexity, item[1].program_id))
    exact = [program for _energy, program in ranked if all(execute(program, source) == target for source, target in demonstrations)]
    if policy and policy.diversity_requirement:
        chosen: list[TransformProgram] = []
        for program in exact:
            if program.operations not in [item.operations for item in chosen]: chosen.append(program)
            if len(chosen) == 2: break
        exact = chosen
    else: exact = exact[:2]
    payload = {"programs": [item.program_id for item in exact], "handoffs": handoffs, "prior": manifest(expanded)["prior_field_hash"]}
    return ArcResult("candidate" if exact else "unknown", tuple(exact), tuple(handoffs), manifest(expanded)["prior_field_hash"], digest(payload), len(programs))


def predict(result: ArcResult, inputs: list[object]) -> list[list[list[list[int]]]]:
    return [[[list(row) for row in execute(program, parse_grid(source))] for program in result.programs] for source in inputs]
