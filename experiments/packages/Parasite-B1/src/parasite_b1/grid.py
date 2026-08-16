"""Exact, zero-parameter compilation for ARC integer grids."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

Grid = tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class Object:
    color: int; cells: tuple[tuple[int, int], ...]; bbox: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class GridIR:
    height: int; width: int; cells: Grid; color_histogram: tuple[tuple[int, int], ...]
    connected_components_4: tuple[Object, ...]; candidate_backgrounds: tuple[int, ...]
    provenance_hash: str


def parse_grid(value: object) -> Grid:
    if not isinstance(value, list) or not value or not all(isinstance(row, list) and row for row in value):
        raise ValueError("GRID_REQUIRED")
    width = len(value[0])
    if len(value) > 30 or width > 30 or any(len(row) != width for row in value):
        raise ValueError("GRID_DIMENSIONS_INVALID")
    if any(not isinstance(cell, int) or not 0 <= cell <= 9 for row in value for cell in row):
        raise ValueError("GRID_SYMBOL_INVALID")
    return tuple(tuple(row) for row in value)


def _objects(grid: Grid) -> tuple[Object, ...]:
    seen: set[tuple[int, int]] = set(); values: list[Object] = []
    for row, cells in enumerate(grid):
        for column, color in enumerate(cells):
            if (row, column) in seen: continue
            stack = [(row, column)]; seen.add((row, column)); component = []
            while stack:
                current_row, current_column = stack.pop(); component.append((current_row, current_column))
                for next_row, next_column in ((current_row - 1, current_column), (current_row + 1, current_column), (current_row, current_column - 1), (current_row, current_column + 1)):
                    if 0 <= next_row < len(grid) and 0 <= next_column < len(grid[0]) and (next_row, next_column) not in seen and grid[next_row][next_column] == color:
                        seen.add((next_row, next_column)); stack.append((next_row, next_column))
            rows, columns = zip(*component); values.append(Object(color, tuple(sorted(component)), (min(rows), min(columns), max(rows), max(columns))))
    return tuple(sorted(values, key=lambda item: (item.color, item.cells)))


def compile_grid(value: object) -> GridIR:
    grid = parse_grid(value); counts = {color: sum(row.count(color) for row in grid) for color in range(10)}
    background = max(counts, key=lambda color: (counts[color], -color))
    return GridIR(len(grid), len(grid[0]), grid, tuple(sorted(counts.items())), _objects(grid), (background,), hashlib.sha256(json.dumps(grid, separators=(",", ":")).encode()).hexdigest())


def as_json(grid: Grid) -> list[list[int]]: return [list(row) for row in grid]


def grid_hash(grid: Grid) -> str: return hashlib.sha256(json.dumps(as_json(grid), separators=(",", ":")).encode()).hexdigest()
