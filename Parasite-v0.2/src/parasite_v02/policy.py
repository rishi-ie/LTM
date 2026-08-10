"""Bounded controlled-English policy adapter; policy text never enters the field."""

from __future__ import annotations

from typing import Any

from parasite_v02.contracts import CompiledPolicyOverlay, ReasoningPolicyRequest
from parasite_v02.integrity import digest

_CORE_OPCODES = frozenset({
    "source_multiplier", "source_authority", "path_decay", "conjunction_mode",
    "prefer_shorter_paths", "alternative_margin", "disclose_opposition", "include_certificate",
})


def compile_overlay(
    request: ReasoningPolicyRequest | None, *, tenant_id: str, reality_id: str, scope_key: str,
    generation_id: str, profile_revision: str, request_hash: str,
) -> tuple[CompiledPolicyOverlay | None, Any | None]:
    """Compile only frozen L9 controlled English and bind it to one request."""
    if request is None:
        return None, None
    try:
        from parasite_l9.policy import compile_policy

        compiled = compile_policy(request.text, request.policy_id, request.revision)
    except (ImportError, ValueError) as exc:
        raise ValueError(str(exc) if isinstance(exc, ValueError) else "POLICY_ENGINE_UNAVAILABLE") from exc
    instructions = tuple((item.opcode, item.value) for item in compiled.instructions)
    if any(opcode not in _CORE_OPCODES for opcode, _value in instructions):
        raise ValueError("POLICY_OPCODE_NOT_AUTHORIZED")
    binding = {
        "policy_hash": compiled.policy_hash, "tenant_id": tenant_id, "reality_id": reality_id,
        "scope_key": scope_key, "generation_id": generation_id,
        "profile_revision": profile_revision, "request_hash": request_hash,
    }
    return CompiledPolicyOverlay(
        request.policy_id, request.revision, compiled.policy_hash, compiled.source_text_hash, instructions,
        tenant_id, reality_id, scope_key, generation_id, profile_revision, request_hash, digest(binding),
    ), compiled
