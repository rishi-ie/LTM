from __future__ import annotations

from parasite_b1.evaluator import pass_at_two, replay
from parasite_b1.grid import compile_grid, parse_grid
from parasite_b1.prior import manifest
from parasite_b1.runtime import predict, solve_task


def test_grid_compilation_round_trip_and_components():
    grid = [[0, 1, 0], [0, 1, 0]]
    result = compile_grid(grid)
    assert result.cells == parse_grid(grid)
    assert result.height == 2 and result.width == 3
    assert manifest()["task_specific_bodies"] == 0


def test_rotation_program_is_selected_and_replayed_independently():
    task = {"train": [{"input": [[1, 0], [2, 3]], "output": [[2, 1], [3, 0]]}], "test": [{"input": [[4, 5], [6, 7]]}]}
    result = solve_task(task, maximum_program_length=1)
    values = predict(result, [task["test"][0]["input"]])[0]
    assert result.disposition == "candidate"
    assert pass_at_two(values, [[6, 4], [7, 5]])
    winner = result.programs[0]
    assert replay(winner.operations, winner.recolor, parse_grid(task["train"][0]["input"])) == parse_grid(task["train"][0]["output"])


def test_invalid_grid_fails_closed():
    try: compile_grid([[10]])
    except ValueError as error: assert str(error) == "GRID_SYMBOL_INVALID"
    else: raise AssertionError("invalid grid was accepted")
