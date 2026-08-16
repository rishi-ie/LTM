"""Exact B2 grid program DSL; every listed opcode is executable."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .grid import Grid

_OLD = ("identity", "rotate90", "rotate180", "rotate270", "reflect_horizontal", "reflect_vertical", "transpose", "crop_nonbackground", "fill_bbox")
_EXPANDED = _OLD + ("outline_bbox", "hollow_bbox", "swap_foreground_background")


@dataclass(frozen=True, slots=True)
class TransformProgram:
    operations: tuple[str, ...]
    recolor: tuple[tuple[int, int], ...] = ()

    @property
    def complexity(self) -> int: return len(self.operations) + bool(self.recolor)

    @property
    def program_id(self) -> str: return "/".join(self.operations) + (":" + repr(self.recolor) if self.recolor else "")


def _background(grid: Grid) -> int: return max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color))
def _rotate(grid: Grid) -> Grid: return tuple(tuple(grid[len(grid) - 1 - column][row] for column in range(len(grid))) for row in range(len(grid[0])))
def _crop(grid: Grid) -> Grid:
    background = _background(grid); points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points); return tuple(tuple(grid[row][column] for column in range(min(columns), max(columns) + 1)) for row in range(min(rows), max(rows) + 1))


def _bbox(grid: Grid, mode: str) -> Grid:
    background = _background(grid); points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points); color = grid[points[0][0]][points[0][1]]; value = [list(row) for row in grid]
    for row in range(min(rows), max(rows) + 1):
        for column in range(min(columns), max(columns) + 1):
            border = row in (min(rows), max(rows)) or column in (min(columns), max(columns))
            value[row][column] = color if mode == "fill" or border else background
    return tuple(tuple(row) for row in value)


def execute(program: TransformProgram, grid: Grid) -> Grid:
    value = grid
    for operation in program.operations:
        if operation == "identity": continue
        if operation == "rotate90": value = _rotate(value)
        elif operation == "rotate180": value = _rotate(_rotate(value))
        elif operation == "rotate270": value = _rotate(_rotate(_rotate(value)))
        elif operation == "reflect_horizontal": value = tuple(tuple(reversed(row)) for row in value)
        elif operation == "reflect_vertical": value = tuple(reversed(value))
        elif operation == "transpose": value = tuple(tuple(row[column] for row in value) for column in range(len(value[0])))
        elif operation == "crop_nonbackground": value = _crop(value)
        elif operation == "fill_bbox": value = _bbox(value, "fill")
        elif operation in {"outline_bbox", "hollow_bbox"}: value = _bbox(value, "outline")
        elif operation == "swap_foreground_background":
            background = _background(value); foreground = next((cell for row in value for cell in row if cell != background), background)
            value = tuple(tuple(foreground if cell == background else background for cell in row) for row in value)
        else: raise ValueError("UNREGISTERED_PRIMITIVE")
    mapping = dict(program.recolor); return tuple(tuple(mapping.get(cell, cell) for cell in row) for row in value)


def recolor_mapping(source: Grid, target: Grid) -> tuple[tuple[int, int], ...] | None:
    if len(source) != len(target) or len(source[0]) != len(target[0]): return None
    mapping: dict[int, int] = {}
    for row in range(len(source)):
        for column in range(len(source[0])):
            old, new = source[row][column], target[row][column]
            if old in mapping and mapping[old] != new: return None
            mapping[old] = new
    return tuple(sorted(mapping.items()))


def enumerate_programs(maximum_length: int, maximum_candidates: int, demonstrations: tuple[tuple[Grid, Grid], ...], *, expanded: bool, policy_stages: tuple[str, ...] = ()) -> tuple[TransformProgram, ...]:
    base = _EXPANDED if expanded else _OLD
    # ponytail: family ordering is the entire B2 policy mechanism; broaden only after residual reopening.
    if "dimensions_first" in policy_stages and any((len(source), len(source[0])) != (len(target), len(target[0])) for source, target in demonstrations): base = ("crop_nonbackground",) + tuple(item for item in base if item != "crop_nonbackground")
    elif "delta_first" in policy_stages: base = ("identity", "outline_bbox", "fill_bbox", "rotate90", "reflect_horizontal") + tuple(item for item in base if item not in {"identity", "outline_bbox", "fill_bbox", "rotate90", "reflect_horizontal"})
    programs: list[TransformProgram] = []
    for length in range(1, maximum_length + 1):
        for operations in product(base, repeat=length):
            if "identity" in operations and len(operations) > 1: continue
            program = TransformProgram(operations)
            transformed = [execute(program, source) for source, _ in demonstrations]
            mappings = [recolor_mapping(value, target) for value, (_, target) in zip(transformed, demonstrations)]
            if all(item is not None for item in mappings) and len(set(mappings)) == 1: programs.append(TransformProgram(operations, mappings[0] or ()))
            programs.append(program)
            if len(programs) >= maximum_candidates: return tuple(dict.fromkeys(programs))
    return tuple(dict.fromkeys(programs))
