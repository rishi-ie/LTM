from __future__ import annotations

from parasite_b2.dsl import TransformProgram, execute
from parasite_b2.evaluator import replay
from parasite_b2.grid import compile_grid, parse_grid
from parasite_b2.policy import compile_policy
from parasite_b2.runtime import predict, solve_task

POLICY = "Compare every demonstration before selecting a rule. Infer the output dimensions before cell values."


def test_grid_has_exact_two_connectivity_views():
    value = compile_grid([[1, 0], [0, 1]])
    assert len(value.components4) == 4
    assert len(value.components8) == 2


def test_policy_is_order_invariant_and_rejects_answers():
    first = compile_policy(POLICY)
    second = compile_policy("Infer the output dimensions before cell values. Compare every demonstration before selecting a rule.")
    assert first.policy_hash == second.policy_hash
    try: compile_policy("Return answer 3.")
    except ValueError as error: assert str(error) == "POLICY_TEXT_UNSUPPORTED"
    else: raise AssertionError("answer instruction accepted")


def test_expanded_program_replays_and_policy_handoff_is_public_only():
    task = {"train": [{"input": [[0, 1, 0], [0, 0, 0], [0, 0, 0]], "output": [[0, 1, 0], [0, 1, 0], [0, 1, 0]]}], "test": [{"input": [[0, 2, 0], [0, 0, 0], [0, 0, 0]]}]}
    result = solve_task(task, expanded=True, policy=compile_policy("Identify what changed and what remained invariant."), maximum_length=1)
    assert result.handoffs and result.disposition in {"candidate", "unknown"}
    program = TransformProgram(("rotate90",))
    assert replay(program.operations, program.recolor, parse_grid([[1, 0], [2, 3]])) == execute(program, parse_grid([[1, 0], [2, 3]]))
    assert predict(result, [task["test"][0]["input"]])
