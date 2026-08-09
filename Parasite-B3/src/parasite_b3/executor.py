"""Active B3 primitive executor; every manifest entry has a real behavior."""

from __future__ import annotations

Grid = tuple[tuple[int, ...], ...]


def parse_grid(value: object) -> Grid:
    if not isinstance(value, list) or not value or not all(isinstance(row, list) and row for row in value): raise ValueError("GRID_REQUIRED")
    if any(len(row) != len(value[0]) for row in value) or any(not isinstance(cell, int) or not 0 <= cell <= 9 for row in value for cell in row): raise ValueError("GRID_INVALID")
    return tuple(tuple(row) for row in value)


def _background(grid: Grid) -> int: return max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color))
def _rotate(grid: Grid) -> Grid: return tuple(tuple(grid[len(grid) - 1 - column][row] for column in range(len(grid))) for row in range(len(grid[0])))


def execute(opcode: str, grid: Grid, recolor: tuple[tuple[int, int], ...] = ()) -> Grid:
    value = grid
    if opcode == "identity": pass
    elif opcode == "rotate90": value = _rotate(value)
    elif opcode == "rotate180": value = _rotate(_rotate(value))
    elif opcode == "rotate270": value = _rotate(_rotate(_rotate(value)))
    elif opcode == "reflect_horizontal": value = tuple(tuple(reversed(row)) for row in value)
    elif opcode == "reflect_vertical": value = tuple(reversed(value))
    elif opcode == "transpose": value = tuple(tuple(row[column] for row in value) for column in range(len(value[0])))
    elif opcode == "crop":
        background = _background(value); points = [(row, column) for row in range(len(value)) for column in range(len(value[0])) if value[row][column] != background]
        if points:
            rows, columns = zip(*points); value = tuple(tuple(value[row][column] for column in range(min(columns), max(columns) + 1)) for row in range(min(rows), max(rows) + 1))
    elif opcode in {"fill_bbox", "outline_bbox", "hollow_bbox"}:
        background = _background(value); points = [(row, column) for row in range(len(value)) for column in range(len(value[0])) if value[row][column] != background]
        if points:
            rows, columns = zip(*points); color = value[points[0][0]][points[0][1]]; mutable = [list(row) for row in value]
            for row in range(min(rows), max(rows) + 1):
                for column in range(min(columns), max(columns) + 1): mutable[row][column] = color if opcode == "fill_bbox" or row in (min(rows), max(rows)) or column in (min(columns), max(columns)) else background
            value = tuple(tuple(row) for row in mutable)
    elif opcode == "swap_foreground_background":
        background = _background(value); foreground = next((cell for row in value for cell in row if cell != background), background); value = tuple(tuple(foreground if cell == background else background for cell in row) for row in value)
    elif opcode != "recolor": raise ValueError("UNREGISTERED_PRIMITIVE")
    mapping = dict(recolor); return tuple(tuple(mapping.get(cell, cell) for cell in row) for row in value)
