from __future__ import annotations

from .contracts import CompiledBenchmarkPolicy, PolicyInstruction, digest

_SENTENCES = {
    "boolean": {
        "Parse the complete expression before evaluation.": "parse_complete_structure",
        "Evaluate nested expressions from the innermost level outward.": "inner_before_outer",
        "Apply negation to its exact operand.": "exact_negation",
        "Combine every required operand.": "joint_constraint_satisfaction",
        "Return only a completely resolved Boolean value.": "require_unique_candidate",
        "Include the verification certificate.": "require_complete_certificate",
    },
    "shuffle": {
        "Construct the complete initial assignment.": "parse_complete_structure",
        "Apply swaps in the stated chronological order.": "chronological_transition",
        "Preserve every assignment not changed by the current swap.": "preserve_unaffected_state",
        "Use the output of one swap as the input to the next.": "chronological_transition",
        "Resolve the requested entity only after every swap.": "require_unique_candidate",
        "Include the verification certificate.": "require_complete_certificate",
    },
    "logic": {
        "Normalize every ordering statement.": "parse_complete_structure",
        "Apply every constraint jointly.": "joint_constraint_satisfaction",
        "Propagate relational consequences until stable.": "transitive_closure",
        "Reject a candidate that violates any constraint.": "reject_any_constraint_violation",
        "Select an answer only when exactly one candidate survives.": "require_unique_candidate",
        "Include the verification certificate.": "require_complete_certificate",
    },
}


def policy_text(family: str) -> str:
    if family not in _SENTENCES:
        raise ValueError("POLICY_FAMILY_UNKNOWN")
    return " ".join(_SENTENCES[family])


def compile_policy(
    text: str, family: str, knowledge_manifest_hash: str, *, policy_id: str = "l10-policy"
) -> CompiledBenchmarkPolicy:
    allowed = _SENTENCES.get(family)
    if allowed is None:
        raise ValueError("POLICY_FAMILY_UNKNOWN")
    sentences = tuple(item.strip() + "." for item in text.split(".") if item.strip())
    if not sentences or any(item not in allowed for item in sentences):
        raise ValueError("POLICY_TEXT_UNSUPPORTED")
    opcodes = tuple(sorted({allowed[item] for item in sentences}))
    instructions = tuple(PolicyInstruction(opcode) for opcode in opcodes)
    policy_hash = digest(
        {
            "family": family,
            "revision": "l10-policy-v1",
            "knowledge": knowledge_manifest_hash,
            "opcodes": opcodes,
        }
    )
    return CompiledBenchmarkPolicy(
        policy_id, family, "l10-policy-v1", instructions, knowledge_manifest_hash, policy_hash
    )


def has(policy: CompiledBenchmarkPolicy | None, opcode: str) -> bool:
    return policy is not None and opcode in {item.opcode for item in policy.instructions}
