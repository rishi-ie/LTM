from __future__ import annotations

from .util import digest

OPERATORS = ("add", "mul", "neg", "int", "var", "atom", "eq", "lt", "le", "and", "or", "not")
ROLES = ("left", "right", "child_0", "child_1", "premise", "conclusion", "assumption", "side_condition")
AXES = ("reality", "scope", "polarity", "modality", "valid_from", "valid_to", "authority", "source_class")


def _codes(values: tuple[str, ...], offset: int) -> dict[str, int]:
    return {value: offset + index for index, value in enumerate(values)}


MANIFEST = {
    "revision": "g2-21-math-codebook/1",
    "operators": _codes(OPERATORS, 1000),
    "roles": _codes(ROLES, 2000),
    "axes": _codes(AXES, 3000),
}
MANIFEST["sha256"] = digest(MANIFEST)


def validate_manifest() -> None:
    values = [code for group in (MANIFEST["operators"], MANIFEST["roles"], MANIFEST["axes"]) for code in group.values()]
    if len(values) != len(set(values)) or any(not 0 < code < 65536 for code in values):
        raise ValueError("G221_CODE_MANIFEST_INVALID")
