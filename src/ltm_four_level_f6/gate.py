"""Monotonic proposal safety gate."""

from __future__ import annotations

from dataclasses import replace

from .schemas import Proposal, validate_action


DEFAULTS = {"confidence": 0.90, "margin": 0.10, "reference_margin": 0.15, "maximum_actions": 3, "maximum_input_chars": 4096}


def gate(proposal: Proposal, source: str, controls: dict | None = None) -> tuple[str, Proposal, tuple[str, ...]]:
    policy = {**DEFAULTS, **(controls or {})}; failures = []
    if len(source) > policy["maximum_input_chars"]: failures.append("INPUT_LIMIT")
    if not 1 <= len(proposal.actions) <= min(3, policy["maximum_actions"]): failures.append("ACTION_LIMIT")
    if proposal.confidence < policy["confidence"]: failures.append("CONFIDENCE")
    if proposal.margin < policy["margin"]: failures.append("MARGIN")
    try:
        for action in proposal.actions: validate_action(action, source)
    except ValueError as error: failures.append(str(error))
    if any(action.act == "unsupported" for action in proposal.actions): failures.append("UNSUPPORTED")
    disposition = "quarantine" if any(value in failures for value in ("INPUT_LIMIT", "ACTION_LIMIT", "ACTION_SCHEMA_INVALID", "SOURCE_SPAN_INVALID", "UNSUPPORTED")) else "clarification_required" if failures else "accepted"
    return disposition, proposal, tuple(dict.fromkeys(failures))
