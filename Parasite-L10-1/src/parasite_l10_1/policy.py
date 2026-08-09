from __future__ import annotations

from .contracts import CompiledBenchmarkPolicy, PolicyInstruction, digest

_POLICIES = {
    "boolean": ("parse_complete_structure", "inner_before_outer", "require_resolved_root"),
    "tracking": ("chronological_transition", "preserve_unaffected_state", "require_complete_sequence"),
    "deduction": ("normalize_comparison_direction", "joint_constraint_satisfaction", "require_unique_candidate"),
}


def compile_policy(family: str, knowledge_hash: str, *, neutral: bool = False, wrong: bool = False) -> CompiledBenchmarkPolicy:
    if family not in _POLICIES:
        raise ValueError(f"unsupported policy family: {family}")
    effective = "tracking" if wrong and family != "tracking" else "boolean" if wrong else family
    opcodes = () if neutral else _POLICIES[effective]
    instructions = tuple(PolicyInstruction(item) for item in sorted(opcodes))
    policy_id = f"{effective}-{'neutral' if neutral else 'policy'}"
    policy_hash = digest((effective, instructions, knowledge_hash))
    return CompiledBenchmarkPolicy(policy_id, effective, instructions, knowledge_hash, policy_hash)


def policy_is_complete(policy: CompiledBenchmarkPolicy | None, family: str) -> bool:
    return policy is not None and policy.family == family and bool(policy.instructions)
