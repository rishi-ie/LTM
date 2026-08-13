from __future__ import annotations

import math

from .contracts import digest

OPCODES = ("source_multiplier", "path_decay", "conjunction_mode", "alternative_margin")
DEFAULTS = (("alternative_margin", "0.05"), ("conjunction_mode", "all"), ("path_decay", "1.0"), ("source_multiplier", "1.0"))


def compile_policy(rows=()):
    rows = tuple(rows)
    values = dict(DEFAULTS)
    seen = set()
    for row in rows:
        if isinstance(row, dict):
            key, value = str(row["opcode"]), str(row["value"])
        else:
            key, value = str(row[0]), str(row[1])
        if key not in OPCODES:
            raise ValueError("UNKNOWN_POLICY_OPCODE")
        if key in seen:
            raise ValueError("DUPLICATE_POLICY_OPCODE")
        if key in {"conjunction_mode"} and value not in {"all", "quorum"}:
            raise ValueError("INVALID_CONJUNCTION_MODE")
        if key != "conjunction_mode":
            number = float(value)
            if not math.isfinite(number) or number <= 0:
                raise ValueError("INVALID_POLICY_VALUE")
        values[key] = value
        seen.add(key)
    return tuple(sorted(values.items()))


def policy_hash(policy) -> str:
    return digest(tuple(policy))
