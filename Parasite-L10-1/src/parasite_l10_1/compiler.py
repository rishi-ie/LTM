from __future__ import annotations

import re
from dataclasses import dataclass

from .contracts import BenchmarkQuestion, digest


@dataclass(frozen=True, slots=True)
class TaskSpec:
    family: str
    payload: tuple
    options: tuple[tuple[str, str], ...]
    graph_hash: str


def _choices(text: str) -> tuple[tuple[str, str], ...]:
    choices = re.findall(r"\(([A-Z])\)\s*([^\n]+)", text)
    return tuple((label, value.strip()) for label, value in choices)


def _bool_tokens(expression: str) -> list[str]:
    return re.findall(r"True|False|true|false|not|and|or|\(|\)", expression)


def _parse_bool(expression: str) -> tuple:
    tokens = _bool_tokens(expression)
    index = 0
    def atom() -> tuple:
        nonlocal index
        if index >= len(tokens):
            raise ValueError("incomplete boolean expression")
        token = tokens[index].lower()
        index += 1
        if token == "not":
            return ("not", atom())
        if token == "(":
            inside = disjunction()
            if index >= len(tokens) or tokens[index] != ")":
                raise ValueError("unclosed grouping")
            index += 1
            return inside
        if token in {"true", "false"}:
            return (token,)
        raise ValueError("invalid boolean token")
    def conjunction() -> tuple:
        nonlocal index
        left = atom()
        while index < len(tokens) and tokens[index].lower() == "and":
            index += 1
            left = ("and", left, atom())
        return left
    def disjunction() -> tuple:
        nonlocal index
        left = conjunction()
        while index < len(tokens) and tokens[index].lower() == "or":
            index += 1
            left = ("or", left, conjunction())
        return left
    tree = disjunction()
    if index != len(tokens):
        raise ValueError("trailing boolean syntax")
    return tree


def _parse_tracking(text: str) -> tuple:
    body = text.split("\n(A)", 1)[0]
    events = re.findall(
        r"(?:First|Then|Finally),?\s+([A-Z][a-z]+) and ([A-Z][a-z]+) "
        r"(?:switch partners|swap books|swap balls|swap their gifts|trade positions)", body
    )
    prefix = re.split(r"(?:Throughout|As the) ", body, maxsplit=1)[0]
    pairs = re.findall(
        r"([A-Z][a-z]+) (?:is dancing with|gets|has|is playing) ([^,.]+)", prefix
    )
    query = re.search(r"At the end[^,]*,\s*([A-Z][a-z]+) (?:is dancing with|has|is playing)", body)
    if not pairs or not events or query is None:
        raise ValueError("unsupported tracking grammar")
    return tuple(pairs), tuple(events), query.group(1)


def _entities(text: str) -> tuple[str, ...]:
    intro = re.search(r"(?:there (?:are|were)|sells) (?:three|five|seven) [^.]*?: ([^.]+)\.", text, re.IGNORECASE)
    if not intro:
        raise ValueError("unsupported deduction entity declaration")
    return tuple(part.strip().removeprefix("and ") for part in re.split(r",\s*|\s+and\s+", intro.group(1)) if part.strip())


def _parse_deduction(text: str) -> tuple:
    # The evaluator and runtime independently normalize individual clauses.  Keep raw
    # clauses here so compilation never selects an answer.
    body = text.split("\n(A)", 1)[0]
    entities = _entities(body)
    clauses = tuple(sentence.strip() for sentence in re.split(r"\.\s*", body) if sentence.strip())[1:]
    if not clauses:
        raise ValueError("missing deduction constraints")
    return entities, clauses


def compile_question(question: BenchmarkQuestion) -> TaskSpec:
    choices = _choices(question.raw_text)
    if not choices:
        choices = tuple((chr(65 + index), item) for index, item in enumerate(question.answer_choices))
    if question.family == "boolean":
        expression = question.raw_text.split(" is", 1)[0].replace("Boolean expression:", "").strip()
        payload = (_parse_bool(expression),)
    elif question.family == "tracking":
        payload = _parse_tracking(question.raw_text)
    elif question.family == "deduction":
        payload = _parse_deduction(question.raw_text)
    else:
        raise ValueError(f"unsupported family: {question.family}")
    return TaskSpec(question.family, payload, choices, digest((question.question_id, question.family, payload, choices)))
