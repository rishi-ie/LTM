"""Independent ARC scoring and program replay; does not import B1 search/runtime."""

from __future__ import annotations

from .grid import Grid, parse_grid


def _rotate(grid: Grid) -> Grid: return tuple(tuple(grid[len(grid) - 1 - column][row] for column in range(len(grid))) for row in range(len(grid[0])))
def _crop(grid: Grid) -> Grid:
    background = max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color)); points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points); return tuple(tuple(grid[row][column] for column in range(min(columns), max(columns) + 1)) for row in range(min(rows), max(rows) + 1))


def _fill_bbox(grid: Grid) -> Grid:
    background = max(range(10), key=lambda color: (sum(row.count(color) for row in grid), -color))
    points = [(row, column) for row in range(len(grid)) for column in range(len(grid[0])) if grid[row][column] != background]
    if not points: return grid
    rows, columns = zip(*points)
    color = grid[points[0][0]][points[0][1]]
    value = [list(row) for row in grid]
    for row in range(min(rows), max(rows) + 1):
        for column in range(min(columns), max(columns) + 1): value[row][column] = color
    return tuple(tuple(row) for row in value)


def replay(operations: tuple[str, ...], recolor: tuple[tuple[int, int], ...], grid: Grid) -> Grid:
    value = grid
    for operation in operations:
        if operation == "identity": pass
        elif operation == "rotate90": value = _rotate(value)
        elif operation == "rotate180": value = _rotate(_rotate(value))
        elif operation == "rotate270": value = _rotate(_rotate(_rotate(value)))
        elif operation == "reflect_horizontal": value = tuple(tuple(reversed(row)) for row in value)
        elif operation == "reflect_vertical": value = tuple(reversed(value))
        elif operation == "transpose": value = tuple(tuple(row[column] for row in value) for column in range(len(value[0])))
        elif operation == "crop_nonbackground": value = _crop(value)
        elif operation == "fill_bbox": value = _fill_bbox(value)
        else: raise ValueError("UNREPLAYABLE_PRIMITIVE")
    mapping = dict(recolor); return tuple(tuple(mapping.get(cell, cell) for cell in row) for row in value)


def pass_at_two(prediction: list[list[list[int]]], expected: object) -> bool:
    target = parse_grid(expected)
    return any(parse_grid(candidate) == target for candidate in prediction[:2])
