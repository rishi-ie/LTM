"""Independent L10 evaluator. It deliberately does not import the runtime solver."""

from __future__ import annotations

import re

from .contracts import BenchmarkQuestion


def _boolean(text: str) -> str:
    expression = re.search(r"Boolean expression:\s*(.+?)\.\s*Choices:", text, re.IGNORECASE)
    if not expression:
        raise ValueError("BOOLEAN_TEXT_INVALID")
    source = (
        expression.group(1)
        .lower()
        .replace("true", "True")
        .replace("false", "False")
        .replace("and", " and ")
        .replace("or", " or ")
        .replace("not", " not ")
    )
    if not re.fullmatch(r"[TrueFalsandornot\s()]+", source):
        raise ValueError("BOOLEAN_TOKENS_INVALID")
    return "true" if bool(eval(source, {"__builtins__": {}}, {})) else "false"


def _shuffle(text: str) -> str:
    initial = re.search(r"Initial order:\s*([^\.]+)", text, re.IGNORECASE)
    target = re.search(r"where is\s+([\w-]+)\?", text, re.IGNORECASE)
    if not initial or not target:
        raise ValueError("SHUFFLE_TEXT_INVALID")
    state = [item.strip() for item in initial.group(1).split(",")]
    for left, right in re.findall(r"Swap\s+([\w-]+)\s+with\s+([\w-]+)", text, re.IGNORECASE):
        left_index, right_index = (
            next(index for index, item in enumerate(state) if item.lower() == left.lower()),
            next(index for index, item in enumerate(state) if item.lower() == right.lower()),
        )
        state[left_index], state[right_index] = state[right_index], state[left_index]
    return str(
        next(
            index + 1 for index, item in enumerate(state) if item.lower() == target.group(1).lower()
        )
    )


def _satisfies(ordering: list[str], statement: str) -> bool:
    words = statement.lower().split()
    left, relation, right = words[0], words[1], words[-1]
    if relation == "before":
        return ordering.index(left) < ordering.index(right)
    if relation == "after":
        return ordering.index(left) > ordering.index(right)
    return abs(ordering.index(left) - ordering.index(right)) == 1


def _logic(text: str) -> str:
    statements = re.findall(r"Constraint:\s*([^\.]+)", text, re.IGNORECASE)
    choices = re.findall(r"([A-Z])=([^;\.]+)", text)
    valid = [
        label
        for label, raw in choices
        if all(
            _satisfies([item.strip().lower() for item in raw.split(",")], statement)
            for statement in statements
        )
    ]
    if len(valid) != 1:
        raise ValueError("LOGIC_NOT_UNIQUE")
    return valid[0]


def expected_answer(question: BenchmarkQuestion) -> str | None:
    try:
        if question.family == "boolean":
            return _boolean(question.raw_text)
        if question.family == "shuffle":
            return _shuffle(question.raw_text)
        if question.family == "logic":
            return _logic(question.raw_text)
    except ValueError:
        return None
    raise ValueError("QUESTION_FAMILY_UNKNOWN")


def verify(question: BenchmarkQuestion, raw_result: dict, expected: str | None) -> dict:
    selected = raw_result.get("selected_choice")
    accepted = raw_result.get("disposition") == "candidate"
    correct = selected == expected
    return {
        "verified": (not accepted or correct) and raw_result.get("factual_operations", []) == [],
        "correct": correct,
        "accepted": accepted,
        "expected": expected,
        "selected": selected,
        "state_hash": raw_result.get("trajectory", [{}])[-1].get("state_hash")
        if raw_result.get("trajectory")
        else None,
    }
