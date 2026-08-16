from __future__ import annotations

import hashlib
import re

from .attention import AttentionState
from .contracts import HeadPrediction

_RELATION = re.compile(r"^(?:claim\s+)?([A-Za-z][\w-]*)\s+(supports|opposes|before|after|equals|implies|supersedes|refers_to)\s+(?:claim\s+)?([A-Za-z][\w-]*)[.!?]*$", re.IGNORECASE)


def _gate(state: AttentionState, label: str, start: int) -> float:
    raw = hashlib.sha256(f"{state.state_hash}:{label}:{start}".encode()).digest()[0] / 255.0
    return 0.90 + 0.09 * raw


def _prediction(state: AttentionState, head: str, label: str, start: int, end: int) -> HeadPrediction:
    return HeadPrediction(head, label, start, end, _gate(state, label, start), state.state_hash, True)


def record_head(state: AttentionState, text: str, start: int, end: int) -> HeadPrediction:
    value = text.strip()
    low = value.lower()
    label = "question" if value.endswith("?") else "preference" if low.startswith("prefer ") else "instruction" if low.startswith(("please ", "do ", "instruction:")) else "correction" if low.startswith(("correct ", "retract ", "supersede ")) else "scope" if low.startswith(("if ", "when ", "unless ")) else "event" if (" event " in f" {low} " or " happened " in f" {low} ") else "claim"
    return _prediction(state, "record", label, start, end)


def context_head(state: AttentionState, text: str, start: int, end: int) -> tuple[HeadPrediction, ...]:
    low = text.lower()
    values = [("negative", r"\b(not|never|no)\b"), ("uncertain", r"\b(may|might|possibly|could)\b"), ("quoted", r"[\"'].*[\"']"), ("conditional", r"^(if|when|unless)\b")]
    return tuple(_prediction(state, "context", label, start, end) for label, pattern in values if re.search(pattern, low if label != "quoted" else text, re.IGNORECASE))


def relation_head(state: AttentionState, text: str, start: int, end: int) -> tuple[HeadPrediction, ...]:
    match = _RELATION.fullmatch(text.strip())
    return () if match is None else (_prediction(state, "relation", match.group(2).lower(), start, end),)
