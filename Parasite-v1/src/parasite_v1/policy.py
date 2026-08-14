"""Deterministic behavioural-policy selection over immutable policy Mumbranes."""

from __future__ import annotations

from .contracts import PolicyDecision, PolicyMumbrane, digest


def decide(
    policies: tuple[PolicyMumbrane, ...], *, intent: str, phase: str, condition: str,
) -> PolicyDecision | None:
    """Return one fail-closed decision; policies never authorize factual claims."""
    selected = tuple(item for item in policies if (
        item.intent == intent and item.phase == phase and item.condition == condition
    ))
    if not selected:
        return None
    actions = {item.action for item in selected}
    presentations = {item.presentation for item in selected}
    conflict = len(actions) != 1 or len(presentations) != 1
    action = "clarification_required" if conflict else next(iter(actions))
    presentation = "inherit" if conflict else next(iter(presentations))
    payload = {
        "intent": intent, "phase": phase, "condition": condition, "action": action,
        "citations_required": any(item.citations_required for item in selected),
        "uncertainty_required": any(item.uncertainty_required for item in selected),
        "presentation": presentation,
        "policy_mumbrane_ids": tuple(item.mumbrane_id for item in selected),
        "source_spans": tuple(item.span for item in selected),
    }
    return PolicyDecision(**payload, decision_sha256=digest(payload))
