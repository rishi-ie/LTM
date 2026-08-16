"""Untrusted natural action proposal adapter."""

from __future__ import annotations

import json
import re

from ltm_four_level_f6.model import QwenBridge
from .contracts import ARGUMENTS, REQUIRED, TOOLS, digest

PROMPT_REVISION = "f7-natural-actions/1"
PROMPT = """Return one JSON object only. Choose tool_id from fs.list,
fs.read_text, fs.search_text, calc.decimal, fs.create_text, fs.patch_exact, or
none. arguments must contain only exact substrings copied from USER. Use:
list PATH; read PATH; search PATH for QUERY; calculate EXPRESSION; create PATH
with CONTENT; replace OLD with NEW in PATH. Never infer missing values.
Format: {"tool_id":"none","arguments":{},"spans":{}}. Every spans value is
[start,end] code-point offsets into USER."""


class NaturalAdvisor:
    def __init__(self, bridge: QwenBridge): self.bridge = bridge

    def propose(self, text: str) -> dict | None:
        raw, certificate = self.bridge._generate(PROMPT, "USER:\n" + text, 160)
        try: value = json.loads(raw)
        except json.JSONDecodeError as exc: raise ValueError("NATURAL_ACTION_JSON_INVALID") from exc
        return validate(value, text, certificate)


class ReplayAdvisor:
    """Deterministic development adapter; never used as execution authority."""
    def propose(self, text: str) -> dict | None:
        patterns = (
            ("fs.search_text", r'(?i)^search\s+(.+?)\s+for\s+["“](.+?)["”]\.?$', ("path", "query")),
            ("fs.read_text", r'(?i)^read\s+(.+?)\.?$', ("path",)),
            ("fs.list", r'(?i)^(?:list|show)\s+(?:files in\s+)?(.+?)\.?$', ("path",)),
            ("calc.decimal", r'(?i)^calculate\s+(.+?)\.?$', ("expression",)),
        )
        for tool, pattern, names in patterns:
            match = re.match(pattern, text)
            if not match: continue
            args = {}; spans = {}
            for name, group in zip(names, range(1, len(names) + 1)):
                args[name] = match.group(group); spans[name] = [match.start(group), match.end(group)]
            return validate({"tool_id": tool, "arguments": args, "spans": spans}, text, {"device": "replay", "probability": 1.0, "margin": 1.0})
        return None


def validate(value: dict, text: str, certificate: dict) -> dict | None:
    if not isinstance(value, dict) or set(value) != {"tool_id", "arguments", "spans"}: raise ValueError("NATURAL_ACTION_SCHEMA_INVALID")
    if value["tool_id"] == "none": return None
    tool = value["tool_id"]; arguments = value["arguments"]; spans = value["spans"]
    if tool not in TOOLS or not isinstance(arguments, dict) or set(arguments) != set(spans) or not REQUIRED[tool] <= set(arguments) or not set(arguments) <= ARGUMENTS[tool]: raise ValueError("NATURAL_ACTION_SCHEMA_INVALID")
    for name, item in spans.items():
        if not isinstance(item, list) or len(item) != 2 or not all(isinstance(number, int) for number in item): raise ValueError("NATURAL_ACTION_SPAN_INVALID")
        start, end = item
        if not 0 <= start < end <= len(text) or text[start:end] != arguments[name]: raise ValueError("NATURAL_ACTION_SPAN_INVALID")
    proposal = {"proposal_revision": "f7-natural-action-proposal/1", "tool_id": tool, "arguments": arguments, "spans": spans, "model_certificate": certificate}
    proposal["proposal_hash"] = digest(proposal); return proposal
