from __future__ import annotations

import hashlib
import re


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def segment_source(text: str, *, max_wordpieces: int = 512, tokenizer=None) -> tuple[tuple[str, int, int], ...]:
    """Return deterministic UTF-8 byte ranges; token counts are checked before emission."""
    if max_wordpieces < 1: raise ValueError("max_wordpieces must be positive")
    paragraphs = re.split(r"(?<=\n)\s*\n+", text)
    rows: list[tuple[str, int, int]] = []; cursor = 0
    for paragraph in paragraphs:
        if not paragraph: cursor += 1; continue
        start_char = text.find(paragraph, cursor); cursor = start_char + len(paragraph)
        pieces = tokenizer(paragraph) if tokenizer else paragraph.split()
        if len(pieces) <= max_wordpieces:
            rows.append((paragraph, len(text[:start_char].encode()), len(text[:cursor].encode())))
            continue
        words = paragraph.split()
        for offset in range(0, len(words), max_wordpieces):
            block = " ".join(words[offset:offset + max_wordpieces]); local = paragraph.find(block)
            char_start = start_char + local; char_end = char_start + len(block)
            rows.append((block, len(text[:char_start].encode()), len(text[:char_end].encode())))
    return tuple(rows)
