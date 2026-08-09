"""Small exact grid DSL and bounded candidate-program construction."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .grid import Grid


@dataclass(frozen=True, slots=True)
class TransformProgram:
    operations: tuple[str, ...]
    recolor: tuple[tuple[int, int], ...] = ()

    @property
    def complexity(self) -> int: return len(self.operations) + bool(self.recolor)

    @property
    def program_id(self) -> str: return "/".join(self.operations) + (":" + repr(self.recolor) if self.recolor else "")


def _rotate(grid: Grid) -> Grid: return tuple(tuple(grid[len(grid) - 1 - column][row] for column in range(len(grid))) for row in range(len(grid[0])))
def _horizontal(grid: Grid) -> Grid: return tuple(tuple(reversed(row)) for row in grid)
def _vertical(grid: Grid) -> Grid: return tuple(reversed(grid))
def _transpose(grid: Grid) -> Grid: return tuple(tuple(row[column] for row in grid) for column in range(len(grid[0])))
def _crop(grid: Grid) -> Grid:
    background = max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color))
    points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points); return tuple(tuple(grid[row][column] for column in range(min(columns), max(columns) + 1)) for row in range(min(rows), max(rows) + 1))
def _fill_bbox(grid: Grid) -> Grid:
    background = max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color)); points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points); color = grid[points[0][0]][points[0][1]]; value = [list(row) for row in grid]
    for row in range(min(rows), max(rows) + 1):
        for column in range(min(columns), max(columns) + 1): value[row][column] = color
    return tuple(tuple(row) for row in value)


def execute(program: TransformProgram, grid: Grid) -> Grid:
    value = grid
    for operation in program.operations:
        if operation == "identity": continue
        elif operation == "rotate90": value = _rotate(value)
        elif operation == "rotate180": value = _rotate(_rotate(value))
        elif operation == "rotate270": value = _rotate(_rotate(_rotate(value)))
        elif operation == "reflect_horizontal": value = _horizontal(value)
        elif operation == "reflect_vertical": value = _vertical(value)
        elif operation == "transpose": value = _transpose(value)
        elif operation == "crop_nonbackground": value = _crop(value)
        elif operation == "fill_bbox": value = _fill_bbox(value)
        else: raise ValueError("UNREGISTERED_PRIMITIVE")
    if program.recolor:
        mapping = dict(program.recolor); value = tuple(tuple(mapping.get(cell, cell) for cell in row) for row in value)
    return value


def recolor_mapping(source: Grid, target: Grid) -> tuple[tuple[int, int], ...] | None:
    if len(source) != len(target) or len(source[0]) != len(target[0]): return None
    mapping: dict[int, int] = {}
    for row in range(len(source)):
        for column in range(len(source[0])):
            old, new = source[row][column], target[row][column]
            if old in mapping and mapping[old] != new: return None
            mapping[old] = new
    return tuple(sorted(mapping.items()))


def enumerate_programs(maximum_length: int, maximum_candidates: int, demonstrations: tuple[tuple[Grid, Grid], ...]) -> tuple[TransformProgram, ...]:
    base = ("identity", "rotate90", "rotate180", "rotate270", "reflect_horizontal", "reflect_vertical", "transpose", "crop_nonbackground", "fill_bbox")
    programs: list[TransformProgram] = []
    for length in range(1, maximum_length + 1):
        for operations in product(base, repeat=length):
            if operations.count("identity") and len(operations) > 1: continue
            candidate = TransformProgram(operations)
            try: transformed = [execute(candidate, source) for source, _target in demonstrations]
            except ValueError: continue
            mappings = [recolor_mapping(source, target) for source, (_original, target) in zip(transformed, demonstrations)]
            if all(mapping is not None for mapping in mappings) and len(set(mappings)) == 1: programs.append(TransformProgram(operations, mappings[0] or ()))
            programs.append(candidate)
            if len(programs) >= maximum_candidates: return tuple(dict.fromkeys(programs))
    return tuple(dict.fromkeys(programs))
