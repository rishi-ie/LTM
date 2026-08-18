"""One-shot output-only MiniMax rendering with strict claim containment."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .contracts import RendererProposal


def _extract_json(response: dict[str, Any]) -> dict[str, Any]:
    content = response.get("content")
    if not isinstance(content, list) or not content or not isinstance(content[0], dict):
        raise ValueError("MINIMAX_RESPONSE_SCHEMA_INVALID")
    text = content[0].get("text")
    if not isinstance(text, str):
        raise TypeError("MINIMAX_RESPONSE_SCHEMA_INVALID")
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].lstrip()
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {"text", "claim_ids", "evidence_ids"}:
        raise ValueError("MINIMAX_PROPOSAL_SCHEMA_INVALID")
    return value


def render(bundle: dict[str, Any], profile: dict[str, Any]) -> RendererProposal:
    key = os.environ.get("MINIMAX_API_KEY")
    if not key:
        raise RuntimeError("MINIMAX_API_KEY_MISSING")
    claim_ids = [item[0] for item in bundle["claims"]]
    evidence_ids = [item[0] for item in bundle["evidence"]]
    payload = {
        "model": profile["model"],
        "max_tokens": 400,
        "temperature": 0,
        "stream": False,
        "messages": [
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "instruction": (
                            "Render a concise conversational response. Use exactly the supplied "
                            "claim_ids and evidence_ids. Add no claims or recommendations. Return "
                            "only JSON with text, claim_ids, evidence_ids."
                        ),
                        "disposition": bundle["disposition"],
                        "claims": bundle["claims"],
                        "evidence": bundle["evidence"],
                        "lineage": bundle["lineage"],
                        "claim_ids": claim_ids,
                        "evidence_ids": evidence_ids,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            }
        ],
    }
    request = urllib.request.Request(
        profile["endpoint"],
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=float(profile["timeout_seconds"])) as response:
        value = _extract_json(json.loads(response.read().decode("utf-8")))
    if not isinstance(value["text"], str) or not value["text"].strip():
        raise ValueError("MINIMAX_TEXT_INVALID")
    if len(value["text"]) > int(profile["maximum_output_characters"]):
        raise ValueError("MINIMAX_TEXT_TOO_LONG")
    if sorted(value["claim_ids"]) != sorted(claim_ids):
        raise ValueError("MINIMAX_CLAIM_CONTAINMENT_FAILURE")
    if sorted(value["evidence_ids"]) != sorted(evidence_ids):
        raise ValueError("MINIMAX_EVIDENCE_CONTAINMENT_FAILURE")
    normalized_text = " ".join(value["text"].casefold().replace("_", " ").split())
    expected_disposition = bundle["disposition"].replace("_", " ")
    if expected_disposition not in normalized_text:
        raise ValueError("MINIMAX_DISPOSITION_OMITTED")
    forbidden = {
        item.replace("_", " ")
        for item in ("approve", "request_changes", "reject", "unknown")
        if item != bundle["disposition"]
    }
    if any(item in normalized_text for item in forbidden):
        raise ValueError("MINIMAX_DISPOSITION_CHANGE")
    return RendererProposal(
        value["text"], tuple(value["claim_ids"]), tuple(value["evidence_ids"])
    )
