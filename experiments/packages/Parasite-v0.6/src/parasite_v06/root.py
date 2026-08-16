"""Closed Root opcode interpreter. Kernel safeguards are intentionally absent."""

from __future__ import annotations

from typing import Any

from .contracts import Unit, digest

DEFAULTS: dict[str, Any] = {
    "active_operators": ("if_all_then", "if_any_then"), "maximum_sweeps": 32,
    "candidate_threshold": 0.5, "alternative_margin": 0.05, "source_multiplier": 1.0,
    "path_decay": 1.0, "conjunction_mode": "all", "primary_weight": 1.0,
    "secondary_weight": 0.7, "weight_weight": 0.8, "disclose_tension": True,
    "response_style": "detailed", "vector_bundle": "symbolic-only",
}
ALLOWED = frozenset(DEFAULTS)


def profile(units: tuple[Unit, ...] | list[Unit]) -> tuple[dict[str, Any], str]:
    values = dict(DEFAULTS)
    seen: set[str] = set()
    for unit in units:
        if unit.tier != "root":
            continue
        opcode, value = unit.payload.get("opcode"), unit.payload.get("value")
        if opcode not in ALLOWED or opcode in seen:
            raise ValueError("ROOT_OPCODE_INVALID")
        seen.add(opcode)
        if opcode == "active_operators":
            if not isinstance(value, list) or not value or set(value) - {"if_all_then", "if_any_then"}:
                raise ValueError("ROOT_OPERATOR_INVALID")
            value = tuple(sorted(value))
        elif opcode == "conjunction_mode":
            if value not in {"all", "quorum"}: raise ValueError("ROOT_CONJUNCTION_INVALID")
        elif opcode == "maximum_sweeps":
            if not isinstance(value, int) or not 1 <= value <= 256: raise ValueError("ROOT_SWEEPS_INVALID")
        elif opcode in {"disclose_tension"}:
            if not isinstance(value, bool): raise ValueError("ROOT_BOOLEAN_INVALID")
        elif opcode in {"response_style", "vector_bundle"}:
            if value not in ({"brief", "detailed"} if opcode == "response_style" else {"symbolic-only"}): raise ValueError("ROOT_VALUE_INVALID")
        else:
            if not isinstance(value, (int, float)) or not 0 < float(value) <= (1.0 if opcode.endswith(("weight", "threshold", "margin", "decay")) else 256.0):
                raise ValueError("ROOT_NUMERIC_INVALID")
            value = float(value)
        values[opcode] = value
    return values, digest(values)
