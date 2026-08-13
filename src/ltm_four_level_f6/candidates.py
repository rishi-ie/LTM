"""Source-faithful candidate construction; Qwen selects acts, kernel validates."""

from __future__ import annotations

import re
import unicodedata

from ltm_r2.codec import digest

from .schemas import Action, Proposal, Span, validate_action


def split_turn(text: str) -> tuple[tuple[str, int, int], ...]:
    cuts = list(re.finditer(r"(?<=[.!?])\s+|,\s+(?=so\b)|\s+(?:and then|then)\s+", text, re.I)); start = 0; rows = []
    for cut in cuts:
        if text[start:cut.start()].strip():
            left = start + len(text[start:cut.start()]) - len(text[start:cut.start()].lstrip()); right = cut.start() - len(text[start:cut.start()]) + len(text[start:cut.start()].rstrip()); rows.append((text[left:right], left, right))
        start = cut.end()
    if text[start:].strip():
        left = start + len(text[start:]) - len(text[start:].lstrip()); right = len(text.rstrip()); rows.append((text[left:right], left, right))
    return tuple(rows)


def proposition_id(tenant: str, reality: str, frame: str, arguments: tuple[tuple[str, str], ...]) -> str:
    return digest(("f6-proposition/1", tenant, reality, frame, tuple((role, unicodedata.normalize("NFC", value)) for role, value in arguments)))


def _trim_span(text: str, start: int, end: int, act: str) -> Span:
    value = text[start:end]; patterns = {
        "question": r"^(?:so\s+)?(?:is|are|can|could|would|do|does|what supports|what opposes|tell me whether)\s+",
        "assertion": r"^(?:please\s+)?(?:remember(?: for (?:this session|now))? that\s+|assume that\s+|note that\s+)",
        "uncertain": r"^(?:maybe|perhaps|possibly|i think|i guess)\s+(?:that\s+)?",
        "correction": r"^(?:actually,?\s*|correct\s+)", "retraction": r"^(?:please\s+)?(?:forget|remove)\s+",
    }
    match = re.match(patterns.get(act, r"$^"), value, re.I)
    if match: start += match.end(); value = text[start:end]
    value = value.strip(" \t\n.,?!\""); start += len(text[start:end]) - len(text[start:end].lstrip(" \t\n\"")); end = start + len(value)
    return Span(start, end, "claim")


def _scope(clause: str, act: str) -> str:
    if act in {"greeting", "farewell", "thanks", "wellbeing", "uncertain", "help", "unsupported"}: return "discourse"
    if act in {"question", "identity", "capabilities", "reality", "explanation"}: return "request"
    if re.search(r"\b(permanent(?:ly)?|durable|reality|across sessions)\b", clause, re.I): return "weight"
    return "secondary"


def propose(turn: dict, bridge) -> Proposal:
    clauses = split_turn(turn["text"])
    if not clauses or len(clauses) > 3: raise ValueError("ACTION_LIMIT")
    actions = []; acts, certificate = bridge.classify_many(tuple(row[0] for row in clauses)); certificates = [certificate]
    mapping = {"assertion": "put_fact", "question": "query", "rule": "put_rule", "correction": "correct", "retraction": "retract", "preference": "preference", "clear": "clear", "identity": "identity", "capabilities": "capabilities", "reality": "reality", "explanation": "explain", "confirm": "confirm", "cancel": "cancel"}
    for index, ((clause, start, end), act) in enumerate(zip(clauses, acts), 1):
        operation = mapping.get(act, "none"); scope = _scope(clause, act); polarity = "negative" if re.search(r"\b(?:not|isn't|aren't|no longer|negative)\b", clause, re.I) else "positive" if operation in {"put_fact", "put_rule", "correct"} else None; modality = "uncertain" if act == "uncertain" else "question" if operation in {"query", "identity", "capabilities", "reality", "explain"} else "instructional" if operation in {"retract", "preference", "clear", "confirm", "cancel"} else "asserted"
        spans = () if operation in {"none", "clear", "identity", "capabilities", "reality", "confirm", "cancel", "preference", "explain"} else (_trim_span(turn["text"], start, end, act),)
        if operation == "put_rule" and (match := re.match(r"(?:if|when)\s+(.+?)(?:,|\s+then\s+)(.+?)[.!?]*$", clause, re.I)):
            spans = (Span(start + match.start(1), start + match.end(1), "premise"), Span(start + match.start(2), start + match.end(2), "conclusion"))
        elif operation == "correct" and (match := re.match(r"(?:actually,?\s*)?(?:correct|change|replace)\s+(.+?)\s+(?:to|with)\s+(.+?)[.!?]*$", clause, re.I)):
            spans = (Span(start + match.start(1), start + match.end(1), "old"), Span(start + match.start(2), start + match.end(2), "new"))
        action = Action(f"a{index}", act, operation, scope, polarity, modality, spans); validate_action(action, turn["text"]); actions.append(action)
    combined = {"certificates": certificates}; confidence = min(row.get("probability", 1.0) for row in certificates); margin = min(row.get("margin", 1.0) for row in certificates); return Proposal(turn["turn_id"], tuple(actions), combined, confidence, margin)
