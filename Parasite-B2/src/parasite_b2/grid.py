"""Exact zero-parameter ARC grid compilation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

Grid = tuple[tuple[int, ...], ...]


@dataclass(frozen=True, slots=True)
class Object:
    colors: tuple[int, ...]
    cells: tuple[tuple[int, int], ...]
    bbox: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class GridIR:
    height: int
    width: int
    cells: Grid
    background: int
    components4: tuple[Object, ...]
    components8: tuple[Object, ...]
    symmetries: tuple[str, ...]
    provenance_hash: str


def parse_grid(value: object) -> Grid:
    if not isinstance(value, list) or not value or not all(isinstance(row, list) and row for row in value): raise ValueError("GRID_REQUIRED")
    width = len(value[0])
    if len(value) > 30 or width > 30 or any(len(row) != width for row in value): raise ValueError("GRID_DIMENSIONS_INVALID")
    if any(not isinstance(cell, int) or not 0 <= cell <= 9 for row in value for cell in row): raise ValueError("GRID_SYMBOL_INVALID")
    return tuple(tuple(row) for row in value)


def _components(grid: Grid, diagonal: bool) -> tuple[Object, ...]:
    seen: set[tuple[int, int]] = set(); result: list[Object] = []
    neighbors = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)) if diagonal else ((-1, 0), (0, -1), (0, 1), (1, 0))
    for row in range(len(grid)):
        for column in range(len(grid[0])):
            if (row, column) in seen: continue
            color = grid[row][column]; stack = [(row, column)]; seen.add((row, column)); cells: list[tuple[int, int]] = []
            while stack:
                current = stack.pop(); cells.append(current)
                for dr, dc in neighbors:
                    nr, nc = current[0] + dr, current[1] + dc
                    if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]) and (nr, nc) not in seen and grid[nr][nc] == color:
                        seen.add((nr, nc)); stack.append((nr, nc))
            rows, columns = zip(*cells); result.append(Object((color,), tuple(sorted(cells)), (min(rows), min(columns), max(rows), max(columns))))
    return tuple(sorted(result, key=lambda item: (item.colors, item.cells)))


def compile_grid(value: object) -> GridIR:
    grid = parse_grid(value); counts = {color: sum(row.count(color) for row in grid) for color in range(10)}; background = max(counts, key=lambda color: (counts[color], -color))
    vertical = tuple(reversed(grid)) == grid; horizontal = tuple(tuple(reversed(row)) for row in grid) == grid
    symmetries = tuple(name for name, present in (("vertical", vertical), ("horizontal", horizontal)) if present)
    return GridIR(len(grid), len(grid[0]), grid, background, _components(grid, False), _components(grid, True), symmetries, hashlib.sha256(json.dumps(grid, separators=(",", ":")).encode()).hexdigest())
