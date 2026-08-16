from __future__ import annotations

import re

from .contracts import SentenceOccurrence, SourceDocument, stable_hash

_ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "prof.", "sr.", "jr.", "st.", "vs.",
    "etc.", "e.g.", "i.e.", "fig.", "no.", "inc.", "dept.", "approx.",
}
_CLOSERS = "\"'”’)]}"
_LIST = re.compile(r"^\s*(?:[-*•]|\d+[.)]|[A-Za-z][.)])\s+")


def _byte_table(text: str) -> tuple[int, ...]:
    values = [0]
    total = 0
    for char in text:
        total += len(char.encode("utf-8"))
        values.append(total)
    return tuple(values)


def _is_boundary(text: str, index: int) -> bool:
    char = text[index]
    if char not in ".!?":
        return False
    if char == ".":
        if 0 < index < len(text) - 1 and text[index - 1].isdigit() and text[index + 1].isdigit():
            return False
        left = text[max(0, index - 12) : index + 1].lower()
        token = re.search(r"[a-z.]+$", left)
        if token and token.group(0) in _ABBREVIATIONS:
            return False
        if re.search(r"(?:\b[A-Z]\.){1,3}$", text[max(0, index - 8) : index + 1]):
            return False
        if index + 2 < len(text) and text[index + 1] == "." and text[index + 2] == ".":
            return False
    cursor = index + 1
    while cursor < len(text) and text[cursor] in _CLOSERS:
        cursor += 1
    return cursor == len(text) or text[cursor].isspace()


def _trim(text: str, start: int, end: int) -> tuple[int, int] | None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return None if start == end else (start, end)


def sentence_spans(text: str) -> tuple[tuple[int, int, int], ...]:
    """Return exact character spans with deterministic paragraph indices."""
    rows: list[tuple[int, int, int]] = []
    paragraph = -1
    for match in re.finditer(r"\S(?:.*?\S)?(?=(?:\r?\n){2,}|\Z)", text, re.DOTALL):
        paragraph += 1
        p_start, p_end = match.span()
        paragraph_text = text[p_start:p_end]
        # Lists are occurrence records line by line. Other paragraphs use punctuation.
        line_spans = list(re.finditer(r"[^\r\n]+", paragraph_text))
        if len(line_spans) > 1 and any(_LIST.match(item.group(0)) for item in line_spans):
            for item in line_spans:
                found = _trim(text, p_start + item.start(), p_start + item.end())
                if found:
                    rows.append((paragraph, *found))
            continue
        start = p_start
        index = p_start
        while index < p_end:
            if _is_boundary(text, index):
                end = index + 1
                while end < p_end and text[end] in _CLOSERS:
                    end += 1
                found = _trim(text, start, end)
                if found:
                    rows.append((paragraph, *found))
                start = end
            index += 1
        found = _trim(text, start, p_end)
        if found:
            rows.append((paragraph, *found))
    return tuple(rows)


def compile_occurrences(document: SourceDocument) -> tuple[SentenceOccurrence, ...]:
    text = document.text
    byte_offsets = _byte_table(text)
    occurrences = []
    for sentence_index, (paragraph, start, end) in enumerate(sentence_spans(text)):
        identity = stable_hash((document.source_hash, byte_offsets[start], byte_offsets[end]))
        occurrences.append(SentenceOccurrence(
            identity, document.source_id, document.document_id, paragraph,
            sentence_index, byte_offsets[start], byte_offsets[end], start, end, text[start:end],
        ))
    return tuple(occurrences)
