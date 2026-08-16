"""Deterministic, claim-audited F7 action realization."""

from __future__ import annotations

import json


def render(bundle: dict) -> str:
    disposition = bundle["disposition"]
    if disposition == "preview": return f'Preview only: {bundle["tool_id"]} with {json.dumps(bundle["arguments"], ensure_ascii=False, sort_keys=True)}. No action ran. Use confirm-action {bundle["confirmation_token"]}.'
    if disposition == "succeeded": return f'Verified action {bundle["tool_id"]} succeeded. Output hash: {bundle["output_hash"]}. The result was recorded for this session.'
    if disposition == "cancelled": return "The pending action was cancelled. No action ran."
    if disposition == "stale": return "The action preview is stale. No action ran. Create a fresh preview."
    if disposition == "clarification_required": return "I need an exact registered tool action and all required parameters. No action ran."
    return "The action was rejected. No action ran."


def audit(bundle: dict, text: str) -> bool:
    if bundle["disposition"] == "preview": return bundle["tool_id"] in text and bundle["confirmation_token"] in text and "No action ran" in text
    if bundle["disposition"] == "succeeded": return bundle["tool_id"] in text and bundle["output_hash"] in text and "succeeded" in text
    return "No action ran" in text
