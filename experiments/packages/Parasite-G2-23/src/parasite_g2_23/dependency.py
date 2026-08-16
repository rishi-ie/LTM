from __future__ import annotations

import re

from .contracts import SentenceDependency, SentenceOccurrence

_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pronoun", re.compile(r"\b(?:he|she|they|them|their|his|hers|it|its|this|that|these|those)\b", re.IGNORECASE)),
    ("deictic", re.compile(r"\b(?:here|there|then|above|below|previously|later)\b", re.IGNORECASE)),
    ("former_latter", re.compile(r"\b(?:former|latter)\b", re.IGNORECASE)),
    ("discourse_continuation", re.compile(r"^\s*(?:however|therefore|thus|moreover|nevertheless|instead|also|consequently)\b", re.IGNORECASE)),
    ("ellipsis", re.compile(r"(?:\.\.\.|…)$")),
)


def classify_dependency(sentence: SentenceOccurrence) -> SentenceDependency:
    reasons: list[str] = []
    spans: list[tuple[int, int]] = []
    for reason, pattern in _CUES:
        for match in pattern.finditer(sentence.exact_text):
            reasons.append(reason)
            spans.append((sentence.character_start + match.start(), sentence.character_start + match.end()))
    stripped = sentence.exact_text.strip()
    if stripped and stripped[-1] not in '.!?"”\'’)]}':
        reasons.append("fragment")
        spans.append((sentence.character_start, sentence.character_end))
    if reasons:
        paired = sorted(set(zip(reasons, spans)), key=lambda item: (item[1], item[0]))
        return SentenceDependency(sentence.sentence_id, "open", tuple(item[0] for item in paired), tuple(item[1] for item in paired))
    return SentenceDependency(sentence.sentence_id, "closed", (), ())

