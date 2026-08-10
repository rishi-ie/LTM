"""Independent checks; this module intentionally does not import runtime."""
from __future__ import annotations

from .contracts import FolioEquilibriumResult, FolioQuery, FolioReality


def replay(reality: FolioReality, query: FolioQuery, result: FolioEquilibriumResult) -> bool:
    known = set(reality.premise_literals)
    for step in result.certificate:
        factor = next((item for item in reality.factors if item.body_id == step.body_id), None)
        if factor is None or factor.outcome != step.outcome or factor.inputs != step.inputs or not all(item in known for item in factor.inputs):
            return False
        known.add(step.outcome)
    pos = query.literal in known
    neg = query.literal.opposite() in known
    expected = "inconsistent" if pos and neg else "true" if pos else "false" if neg else "unknown"
    return expected == result.disposition and result.reality_hash == reality.generation_hash


def classify_label(result: FolioEquilibriumResult) -> str:
    return result.disposition if result.disposition in {"true", "false", "unknown", "inconsistent"} else "unknown"
