"""Bounded local question grounding."""

from __future__ import annotations

from typing import Any

from .dimensions import construction_regex


def ground_question(question: str, dimensions: list[dict[str, Any]]) -> tuple[str, str, str]:
    matches = []
    for dimension in dimensions:
        for contract in dimension.get("questions", []):
            slots = contract.get("slots", {})
            for construction in contract.get("constructions", []):
                found = construction_regex(construction, slots).fullmatch(question.strip())
                if found:
                    target_slot = contract["target_parameter"]
                    matches.append((dimension["dimension_id"], contract["intent"], found[target_slot]))
    unique = sorted(set(matches))
    if not unique:
        raise ValueError("QUESTION_UNSUPPORTED")
    if len(unique) != 1:
        raise ValueError("QUESTION_AMBIGUOUS")
    return unique[0]

