"""Deterministic behavioural-policy selection over immutable policy Mumbranes."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from .contracts import (
    PolicyDecision,
    PolicyMumbrane,
    ReasoningPolicyMumbrane,
    SourceEnvelope,
    SourceSpan,
    digest,
)

_TIER = re.compile(
    r"prefer (primary|weight|secondary) evidence by factor ([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_AUTHORITY = re.compile(
    r"prefer higher-authority evidence by factor ([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_SHORTER = re.compile(
    r"prefer shorter verified paths by factor ([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class ReasoningPolicyProjection:
    policy_ids: tuple[str, ...]
    policy_sha256: str
    bias: np.ndarray
    length_factor: float


def validate_reasoning_policy_conflicts(policies: tuple[Any, ...]) -> None:
    values: dict[tuple[str, str | None], float] = {}
    for item in policies:
        opcode = item.opcode if hasattr(item, "opcode") else str(item["opcode"])
        selector = item.selector if hasattr(item, "selector") else item.get("selector")
        factor = float(item.factor if hasattr(item, "factor") else item["factor"])
        key = opcode, selector
        if key in values and values[key] != factor:
            raise ValueError("REASONING_POLICY_CONFLICT")
        values[key] = factor


def project_reasoning_policies(
    policies: tuple[ReasoningPolicyMumbrane, ...], mumbranes: tuple[Any, ...],
    *, reality_id: str, scope_id: str,
) -> ReasoningPolicyProjection:
    """Project applicable immutable policies into bounded energy coefficients."""
    active = tuple(sorted((item for item in policies if (
        item.reality_id == reality_id and item.scope_id in {"global", scope_id}
    )), key=lambda item: item.mumbrane_id))
    validate_reasoning_policy_conflicts(active)
    values: dict[tuple[str, str | None], float] = {}
    for item in active:
        key = item.opcode, item.selector
        if key in values and values[key] != item.factor:
            raise ValueError("REASONING_POLICY_CONFLICT")
        values[key] = item.factor
    bias = np.zeros(len(mumbranes), dtype=np.float64)
    for (opcode, selector), factor in sorted(values.items()):
        if opcode == "tier_preference":
            bias += np.array([
                math.log(factor) if item.tier == selector else 0.0 for item in mumbranes
            ])
        elif opcode == "authority_preference":
            bias += np.array([
                math.log(1.0 + (factor - 1.0) * item.authority) for item in mumbranes
            ])
    length_factor = values.get(("shorter_paths", None), 1.0)
    payload = {
        "revision": "reasoning-policy-projection-v1",
        "policy_ids": tuple(item.mumbrane_id for item in active),
        "instructions": tuple((opcode, selector, factor) for (opcode, selector), factor in sorted(values.items())),
        "mumbrane_ids": tuple(item.mumbrane_id for item in mumbranes),
        "bias": bias,
        "length_factor": length_factor,
    }
    return ReasoningPolicyProjection(
        tuple(item.mumbrane_id for item in active), digest(payload), bias, length_factor,
    )


def compile_reasoning_policy(
    source: SourceEnvelope, compiler_sha256: str,
) -> tuple[ReasoningPolicyMumbrane, ...]:
    """Compile the bounded Root v17 policy language without a provider call."""
    if source.kind != "reasoning_policy" or source.tier != "primary":
        raise ValueError("REASONING_POLICY_SOURCE_INVALID")
    byte_offsets = [0]
    for char in source.text:
        byte_offsets.append(byte_offsets[-1] + len(char.encode("utf-8")))
    sentences = tuple(
        item.strip() for item in re.split(r"\.\s+(?=[A-Za-z])", source.text.strip().rstrip("."))
        if item.strip()
    )
    if not 1 <= len(sentences) <= 4:
        raise ValueError("REASONING_POLICY_INSTRUCTION_COUNT")
    rows = []
    seen: set[tuple[str, str | None]] = set()
    cursor = 0
    for text in sentences:
        start = source.text.find(text, cursor)
        if start < 0:
            raise ValueError("REASONING_POLICY_GROUNDING_INVALID")
        end, cursor = start + len(text), start + len(text)
        tier = _TIER.fullmatch(text)
        authority = _AUTHORITY.fullmatch(text)
        shorter = _SHORTER.fullmatch(text)
        if tier:
            opcode, selector, factor = "tier_preference", tier.group(1).lower(), float(tier.group(2))
        elif authority:
            opcode, selector, factor = "authority_preference", None, float(authority.group(1))
        elif shorter:
            opcode, selector, factor = "shorter_paths", None, float(shorter.group(1))
        else:
            raise ValueError("REASONING_POLICY_TEXT_UNSUPPORTED")
        key = (opcode, selector)
        if key in seen:
            raise ValueError("REASONING_POLICY_CONFLICT")
        seen.add(key)
        span = SourceSpan(start, end, byte_offsets[start], byte_offsets[end], text)
        base = {
            "source_id": source.source_id, "source_sha256": source.source_sha256,
            "span": span, "opcode": opcode, "selector": selector, "factor": factor,
            "scope_id": source.scope_id, "reality_id": source.reality_id,
            "compiler_sha256": compiler_sha256,
        }
        identifier = digest(("reasoning-policy-mumbrane/1", base))
        rows.append(ReasoningPolicyMumbrane(
            identifier, source.source_id, source.source_sha256, span, opcode, selector,
            factor, source.scope_id, source.reality_id, compiler_sha256,
            digest((identifier, base)),
        ))
    return tuple(rows)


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
