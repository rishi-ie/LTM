"""Deterministic live-turn classification."""

from __future__ import annotations

import re

from .compiler import segment

SOCIAL = re.compile(r"^(hi|hello|hey|thanks|thank you)[!. ]*$", re.IGNORECASE)


def split_live_turn(text: str) -> tuple[tuple[str, ...], str | None]:
    statements, questions = [], []
    for _start, _end, sentence in segment(text):
        if SOCIAL.fullmatch(sentence.strip()):
            continue
        if sentence.rstrip().endswith("?"):
            questions.append(sentence)
        else:
            statements.append(sentence)
    if len(questions) > 1:
        raise ValueError("MULTIPLE_QUESTIONS_UNSUPPORTED")
    return tuple(statements), questions[0] if questions else None

