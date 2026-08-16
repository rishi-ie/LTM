"""Deterministic, closed controlled-English parser for F5."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import unicodedata
from typing import Any

from ltm_r2.codec import digest

REVISION = "controlled-conversation/1"
QUOTED = r'"(?:\\.|[^"\\])*"'
POLARITY = r"(?P<polarity>positive|negative)"


@dataclass(frozen=True, slots=True)
class ParsedTurn:
    intent: str
    tier: str | None = None
    polarity: str | None = None
    claims: tuple[tuple[str, int, int], ...] = ()
    style: str | None = None
    token: str | None = None
    choice: str | None = None


def atom_id(tenant: str, reality: str, label: str) -> str:
    return digest(("f5-atom/1", tenant, reality, unicodedata.normalize("NFC", label)))


def _claim(match: re.Match[str], name: str) -> tuple[str, int, int]:
    raw = match.group(name)
    value = json.loads(raw)
    if not isinstance(value, str) or not value or len(value) > 512 or any(ord(char) < 32 for char in value):
        raise ValueError("CLAIM_INVALID")
    value = unicodedata.normalize("NFC", value)
    start, end = match.span(name)
    return value, start + 1, end - 1


def _list_claims(match: re.Match[str]) -> tuple[tuple[str, int, int], ...]:
    raw = match.group("inputs")
    values = json.loads(raw)
    if not isinstance(values, list) or not 1 <= len(values) <= 8 or not all(isinstance(value, str) and value for value in values):
        raise ValueError("RULE_INPUTS_INVALID")
    base = match.start("inputs")
    tokens = list(re.finditer(QUOTED, raw))
    if len(tokens) != len(values):
        raise ValueError("RULE_INPUTS_INVALID")
    result = []
    for token, expected in zip(tokens, values):
        value = unicodedata.normalize("NFC", json.loads(token.group()))
        if value != unicodedata.normalize("NFC", expected) or len(value) > 512 or any(ord(char) < 32 for char in value):
            raise ValueError("CLAIM_INVALID")
        result.append((value, base + token.start() + 1, base + token.end() - 1))
    return tuple(result)


FACT = re.compile(rf"(?:Assume|Remember) for this session: {POLARITY} (?P<claim>{QUOTED})\.")
WEIGHT_FACT = re.compile(rf"(?:Propose|Add) for this reality: {POLARITY} (?P<claim>{QUOTED})\.")
SESSION_RULE = re.compile(rf"(?:Create|Add) a session rule from (?P<inputs>\[.*\]) to {POLARITY} (?P<claim>{QUOTED})\.")
WEIGHT_RULE = re.compile(rf"(?:Propose|Add) a reality rule from (?P<inputs>\[.*\]) to {POLARITY} (?P<claim>{QUOTED})\.")
QUERY = re.compile(rf"Is (?P<claim>{QUOTED}) supported\?")
SUPPORT = re.compile(rf"What (?P<mode>supports|opposes) (?P<claim>{QUOTED})\?")
ESTABLISH = re.compile(rf"What can you currently establish about (?P<claim>{QUOTED})\?")
CORRECT = re.compile(rf"Correct in this (?P<scope>session|reality) (?P<old>{QUOTED}) to {POLARITY} (?P<claim>{QUOTED})\.")
REMOVE = re.compile(rf"(?P<verb>Forget from this session|Remove from this reality): (?P<claim>{QUOTED})\.")
PREFERENCE = re.compile(r"Use (brief|evidence) responses for this session\.")
INTERACTION = re.compile(r"(?P<action>confirm|cancel) (?P<token>[0-9a-f]{64})")
SELECT = re.compile(r"select (?P<token>[0-9a-f]{64}) (?P<choice>[0-9a-f]{16})")


def parse(text: str) -> ParsedTurn:
    if not isinstance(text, str) or not text or len(text) > 4096 or any(ord(char) < 32 and char not in "\t\n" for char in text):
        raise ValueError("TURN_TEXT_INVALID")
    for pattern, intent, tier in ((FACT, "put_fact", "secondary"), (WEIGHT_FACT, "put_fact", "weight")):
        if match := pattern.fullmatch(text):
            return ParsedTurn(intent, tier, match.group("polarity"), (_claim(match, "claim"),))
    for pattern, tier in ((SESSION_RULE, "secondary"), (WEIGHT_RULE, "weight")):
        if match := pattern.fullmatch(text):
            return ParsedTurn("put_rule", tier, match.group("polarity"), _list_claims(match) + (_claim(match, "claim"),))
    if match := QUERY.fullmatch(text): return ParsedTurn("query", claims=(_claim(match, "claim"),))
    if match := SUPPORT.fullmatch(text): return ParsedTurn("query_" + match.group("mode"), claims=(_claim(match, "claim"),))
    if match := ESTABLISH.fullmatch(text): return ParsedTurn("query", claims=(_claim(match, "claim"),))
    if match := CORRECT.fullmatch(text): return ParsedTurn("correct", "secondary" if match.group("scope") == "session" else "weight", match.group("polarity"), (_claim(match, "old"), _claim(match, "claim")))
    if match := REMOVE.fullmatch(text): return ParsedTurn("retract", "secondary" if match.group("verb").startswith("Forget") else "weight", claims=(_claim(match, "claim"),))
    if match := PREFERENCE.fullmatch(text): return ParsedTurn("preference", "secondary", style=match.group(1))
    if text == "Clear this session.": return ParsedTurn("clear", "secondary")
    if text == "Who are you?": return ParsedTurn("identity")
    if text == "Which reality is active?": return ParsedTurn("reality")
    if text == "What can you do?": return ParsedTurn("capabilities")
    if match := INTERACTION.fullmatch(text): return ParsedTurn(match.group("action"), token=match.group("token"))
    if match := SELECT.fullmatch(text): return ParsedTurn("select", token=match.group("token"), choice=match.group("choice"))
    raise ValueError("CONTROLLED_GRAMMAR_REQUIRED")


def proposal_view(parsed: ParsedTurn, *, tenant: str, reality: str) -> dict[str, Any]:
    return {"intent": parsed.intent, "tier": parsed.tier, "polarity": parsed.polarity, "claims": tuple({"label": label, "atom_id": atom_id(tenant, reality, label), "start": start, "end": end} for label, start, end in parsed.claims), "style": parsed.style}
