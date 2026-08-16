"""Strict deterministic realization from authorized F5 bundles."""

from __future__ import annotations

import re

from ltm_r2.codec import digest


def _display(value: str) -> str:
    return value.replace("“", "\\u201c").replace("”", "\\u201d")


def render(bundle: dict, style: str) -> tuple[str, str]:
    disposition = bundle["disposition"]
    reality = bundle["reality_id"]
    label = None if bundle.get("label") is None else _display(bundle["label"])
    if disposition == "candidate":
        polarity = bundle["polarity"]
        text = f'In reality “{reality}”, the verified polarity for “{label}” is {polarity}.'
        if style == "evidence":
            text += f' Support: {bundle["support_score"]:.6f}; opposition: {bundle["opposition_score"]:.6f}; tension: {bundle["tension"]:.6f}; sources: {", ".join(bundle["contributors"]) or "none"}.'
    elif disposition == "alternatives":
        text = f'In reality “{reality}”, both positive and negative support remain for “{label}”; no unique result is authorized. Tension: {bundle["tension"]:.6f}.'
    elif disposition == "unknown":
        text = f'The current state of reality “{reality}” does not establish “{label}”.'
    elif disposition == "clarification_required":
        text = "I need one exact active occurrence before I can apply that change. No active state was changed."
    elif disposition == "quarantine":
        text = "That turn is outside the controlled grammar or failed validation. No active state was changed."
    elif disposition == "preview":
        text = f'Preview only for reality “{reality}”. Confirm token {bundle["confirmation_token"]}; no active state was changed.'
    elif disposition == "committed":
        text = f'The {bundle["tier"]} change was compiled and verified in reality “{reality}”.'
    elif disposition == "identity":
        text = f'I am {bundle["identity"]}, operating in reality “{reality}”. I use controlled commands and make no claim of consciousness.'
    elif disposition == "reality":
        text = f'The active reality is “{reality}”; Root generation {bundle["root_generation"]} and state generation {bundle["state_generation"]} are verified.'
    elif disposition == "capabilities":
        text = "I accept controlled commands, maintain session context, preview persistent changes, execute bounded structured reasoning, disclose conflicts, and abstain when unsupported."
    else:
        text = bundle.get("message", "No factual response was authorized.")
    return text, digest(("grounded-realization/1", bundle["authorization_hash"], style, text))


def audit(bundle: dict, text: str) -> bool:
    quoted = set(re.findall(r"“([^”]*)”", text))
    permitted = {bundle["reality_id"]}
    if bundle.get("label") is not None: permitted.add(_display(bundle["label"]))
    if not quoted <= permitted: return False
    if bundle["disposition"] == "candidate" and bundle["polarity"] not in text: return False
    if bundle["disposition"] in {"clarification_required", "quarantine", "preview"} and "No active state was changed" not in text and "no active state was changed" not in text: return False
    if bundle["disposition"] == "alternatives" and "no unique result" not in text: return False
    return True
