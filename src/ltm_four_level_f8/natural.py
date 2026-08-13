"""Untrusted natural plan proposal boundary."""

from __future__ import annotations

import json
import re

from ltm_four_level_f6.model import QwenBridge
from ltm_four_level_f7.contracts import digest

PROMPT_REVISION = "f8-natural-plans/1"
PROMPT = """Return one JSON object only. Propose a linear plan with one to
three steps using fs.list, fs.read_text, fs.search_text, calc.decimal,
fs.create_text, or fs.patch_exact. Copy every literal exactly from USER.
Dependencies may use only unique search/list output paths. At most one write,
and only final. If values are missing return {\"steps\":[],\"spans\":[]}.
Format: {\"purpose\":\"exact USER text\",\"steps\":[F8 public step objects],
\"spans\":[[start,end],...]}. Never execute or confirm."""


class NaturalPlanAdvisor:
    def __init__(self, bridge: QwenBridge): self.bridge = bridge
    def propose(self, text: str) -> dict | None:
        raw, certificate = self.bridge._generate(PROMPT, "USER:\n" + text, 512)
        try: value = json.loads(raw)
        except json.JSONDecodeError as exc: raise ValueError("NATURAL_PLAN_JSON_INVALID") from exc
        return validate(value, text, certificate)


class ReplayPlanAdvisor:
    """Deterministic development advisor; never execution authority."""
    def propose(self, text: str) -> dict | None:
        match = re.fullmatch(r'(?i)search (.+?) for ["“](.+?)["”],? then read (?:the )?unique match\.?', text)
        if match:
            path, query = match.group(1), match.group(2)
            steps = [
                {"step_id": "s1", "tool_id": "fs.search_text", "arguments": {"path": {"literal": path}, "query": {"literal": query}}},
                {"step_id": "s2", "tool_id": "fs.read_text", "arguments": {"path": {"binding": {"step_id": "s1", "selector": {"op": "unique", "path": ["output"], "project": ["path"]}}}}},
            ]
            return {"proposal_revision": "f8-natural-plan-proposal/1", "purpose": text, "steps": steps, "spans": [[match.start(1), match.end(1)], [match.start(2), match.end(2)]], "model_certificate": {"device": "replay", "probability": 1.0, "margin": 1.0}, "proposal_hash": digest(steps)}
        match = re.fullmatch(r'(?i)calculate (.+?)\.?', text)
        if match:
            steps = [{"step_id": "s1", "tool_id": "calc.decimal", "arguments": {"expression": {"literal": match.group(1)}}}]
            return {"proposal_revision": "f8-natural-plan-proposal/1", "purpose": text, "steps": steps, "spans": [[match.start(1), match.end(1)]], "model_certificate": {"device": "replay", "probability": 1.0, "margin": 1.0}, "proposal_hash": digest(steps)}
        return None


def validate(value: dict, text: str, certificate: dict) -> dict | None:
    if not isinstance(value, dict) or set(value) != {"purpose", "steps", "spans"} or not isinstance(value["steps"], list) or not isinstance(value["spans"], list): raise ValueError("NATURAL_PLAN_SCHEMA_INVALID")
    if not value["steps"]: return None
    for span in value["spans"]:
        if not isinstance(span, list) or len(span) != 2 or not all(isinstance(item, int) for item in span) or not 0 <= span[0] < span[1] <= len(text): raise ValueError("NATURAL_PLAN_SPAN_INVALID")
    proposal = {"proposal_revision": "f8-natural-plan-proposal/1", "purpose": value["purpose"], "steps": value["steps"], "spans": value["spans"], "model_certificate": certificate}
    proposal["proposal_hash"] = digest(proposal); return proposal
