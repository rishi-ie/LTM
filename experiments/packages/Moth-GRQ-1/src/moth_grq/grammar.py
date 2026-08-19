"""Frozen controlled-natural-chat grammar for production grounding."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from moth.hashing import digest

from .contracts import PropositionRef

OBJECT = r"[A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*){0,2}"
STATE = (
    r"(?!may\b|might\b|could\b|should\b|would\b|possibly\b|probably\b)"
    r"[a-z][a-z0-9_-]*(?:\s+(?!is\b|then\b|and\b)[a-z][a-z0-9_-]*){0,2}"
)


@dataclass(frozen=True, slots=True)
class ParsedFact:
    proposition: PropositionRef
    polarity: int
    construction_id: str


@dataclass(frozen=True, slots=True)
class ParsedRule:
    premises: tuple[tuple[PropositionRef, int], ...]
    consequent: PropositionRef
    consequent_polarity: int
    construction_id: str


def canonical(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def proposition(object_surface: str, state_surface: str) -> PropositionRef:
    return PropositionRef(
        object_surface.strip(),
        state_surface.strip(),
        digest(canonical(object_surface).encode(), "moth-grq/object/1"),
        digest(canonical(state_surface).encode(), "moth-grq/state/1"),
    )


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(r"^\s*" + pattern + r"\s*$", re.IGNORECASE)


NEGATIVE_FACTS = (
    ("fact-negative-is-not", _compile(rf"(?P<o>{OBJECT}) is not (?P<s>{STATE})\.")),
    (
        "fact-negative-false",
        _compile(rf"It is false that (?P<o>{OBJECT}) is (?P<s>{STATE})\."),
    ),
    (
        "fact-negative-evidence",
        _compile(
            rf"According to the current evidence, (?P<o>{OBJECT}) is not (?P<s>{STATE})\."
        ),
    ),
)
POSITIVE_FACTS = (
    ("fact-positive-is", _compile(rf"(?P<o>{OBJECT}) is (?P<s>{STATE})\.")),
    ("fact-positive-remains", _compile(rf"(?P<o>{OBJECT}) remains (?P<s>{STATE})\.")),
    (
        "fact-positive-established",
        _compile(rf"It is established that (?P<o>{OBJECT}) is (?P<s>{STATE})\."),
    ),
    (
        "fact-positive-evidence",
        _compile(
            rf"According to the current evidence, (?P<o>{OBJECT}) is (?P<s>{STATE})\."
        ),
    ),
)

ONE_RULE = _compile(
    rf"If (?P<oa>{OBJECT}) is (?P<na>not )?(?P<sa>{STATE}), "
    rf"then (?P<ob>{OBJECT}) is (?P<nb>not )?(?P<sb>{STATE})\."
)
WHENEVER_RULE = _compile(
    rf"Whenever (?P<oa>{OBJECT}) is (?P<sa>{STATE}), "
    rf"(?P<ob>{OBJECT}) is (?P<sb>{STATE})\."
)
IMPLIES_RULE = _compile(
    rf"(?P<oa>{OBJECT}) being (?P<sa>{STATE}) implies that "
    rf"(?P<ob>{OBJECT}) is (?P<sb>{STATE})\."
)
CONJUNCTION_RULE = _compile(
    rf"If (?P<oa>{OBJECT}) is (?P<na>not )?(?P<sa>{STATE}) and "
    rf"(?P<ob>{OBJECT}) is (?P<nb>not )?(?P<sb>{STATE}), "
    rf"then (?P<oc>{OBJECT}) is (?P<nc>not )?(?P<sc>{STATE})\."
)

QUESTIONS = (
    (
        "question-is",
        _compile(rf"Is (?P<o>{OBJECT}) (?P<s>{STATE})\?"),
    ),
    (
        "question-established",
        _compile(rf"Is it established that (?P<o>{OBJECT}) is (?P<s>{STATE})\?"),
    ),
    (
        "question-status",
        _compile(rf"What is the status of (?P<o>{OBJECT}) being (?P<s>{STATE})\?"),
    ),
)


def parse_statement(text: str) -> ParsedFact | ParsedRule | None:
    for construction_id, pattern in NEGATIVE_FACTS:
        if match := pattern.fullmatch(text):
            return ParsedFact(proposition(match["o"], match["s"]), -1, construction_id)
    for construction_id, pattern in POSITIVE_FACTS:
        if match := pattern.fullmatch(text):
            return ParsedFact(proposition(match["o"], match["s"]), 1, construction_id)
    if match := CONJUNCTION_RULE.fullmatch(text):
        return ParsedRule(
            (
                (proposition(match["oa"], match["sa"]), -1 if match["na"] else 1),
                (proposition(match["ob"], match["sb"]), -1 if match["nb"] else 1),
            ),
            proposition(match["oc"], match["sc"]),
            -1 if match["nc"] else 1,
            "rule-conjunction",
        )
    if match := ONE_RULE.fullmatch(text):
        return ParsedRule(
            ((proposition(match["oa"], match["sa"]), -1 if match["na"] else 1),),
            proposition(match["ob"], match["sb"]),
            -1 if match["nb"] else 1,
            "rule-if",
        )
    if match := WHENEVER_RULE.fullmatch(text):
        return ParsedRule(
            ((proposition(match["oa"], match["sa"]), 1),),
            proposition(match["ob"], match["sb"]),
            1,
            "rule-whenever",
        )
    if match := IMPLIES_RULE.fullmatch(text):
        return ParsedRule(
            ((proposition(match["oa"], match["sa"]), 1),),
            proposition(match["ob"], match["sb"]),
            1,
            "rule-implies",
        )
    return None


def parse_question(text: str) -> tuple[str, PropositionRef]:
    matches = [
        (construction_id, proposition(match["o"], match["s"]))
        for construction_id, pattern in QUESTIONS
        if (match := pattern.fullmatch(text.strip()))
    ]
    if len(matches) != 1:
        raise ValueError("GRQ_QUESTION_UNSUPPORTED" if not matches else "GRQ_QUESTION_AMBIGUOUS")
    return matches[0]
