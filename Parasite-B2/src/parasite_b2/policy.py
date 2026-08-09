"""Allowlisted, task-independent ARC reasoning-handoff compiler."""

from __future__ import annotations

from .contracts import CompiledArcPolicy, digest

_TEXT = {
    "compare every demonstration before selecting a rule": "compare_all",
    "infer the output dimensions before cell values": "dimensions_first",
    "separate object-level and whole-grid hypotheses": "object_global",
    "treat colors as arbitrary symbols": "color_invariant",
    "identify what changed and what remained invariant": "delta_first",
    "explain every changed output cell": "complete_explanation",
    "preserve unexplained input structure": "preserve_input",
    "bind parameters only from observed demonstrations": "observed_bindings",
    "require one program to satisfy every demonstration": "all_demonstrations",
    "reopen hypotheses from unresolved mismatch regions": "residual_reopen",
    "prefer shorter complete explanations": "shorter_complete",
    "retain two semantically diverse exact programs": "diverse_two",
    "test rotation, reflection and color-permutation equivariance": "equivariance",
    "reject rules that depend on storage order or task identifiers": "order_id_invariant",
    "verify the selected programs independently": "independent_verify",
}


def compile_policy(text: str, policy_id: str = "arc-reasoning-v1") -> CompiledArcPolicy:
    if not isinstance(text, str) or not text.strip(): raise ValueError("POLICY_TEXT_EMPTY")
    sentences = [item.strip().lower().rstrip(".") for item in text.split(".") if item.strip()]
    if not 1 <= len(sentences) <= len(_TEXT): raise ValueError("POLICY_INSTRUCTION_COUNT")
    if any(item not in _TEXT for item in sentences): raise ValueError("POLICY_TEXT_UNSUPPORTED")
    stages = tuple(sorted({_TEXT[item] for item in sentences}))
    payload = {"revision": "b2-policy-v1", "stages": stages}
    return CompiledArcPolicy(policy_id, "b2-policy-v1", stages, ("whole_grid", "object", "color", "mask"), ("color", "storage_order"), ("reopen" if "residual_reopen" in stages else "none",), ("demonstration_error", "complexity"), "diverse_two" in stages, digest(payload))
