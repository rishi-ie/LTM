from __future__ import annotations

from .contracts import hash_json

POLICY_LINES = (
    "Normalize every formula before reasoning.",
    "Apply all premises jointly.",
    "Preserve explicit negation.",
    "Propagate universal rules over compatible witnesses.",
    "Keep true, false and unknown separate.",
    "Retain both sides of a contradiction.",
    "Authorize a conclusion only after complete verification.",
)

OPERATORS = (
    "positive_literal", "negative_literal", "conjunction", "disjunction",
    "universal_instantiation", "existential_witness", "modus_ponens",
    "equivalence_expansion", "signed_query", "signed_opposition",
)


def manifest() -> dict:
    bodies = [{"body_id": f"b4-{name}", "operator": name} for name in OPERATORS]
    return {
        "revision": "parasite-b4-knowledge/1",
        "operators": list(OPERATORS),
        "bodies": bodies,
        "body_count": len(bodies),
        "semantic_hash": hash_json(bodies),
        "factual_operations": [],
    }


def policy_manifest() -> dict:
    return {
        "policy_id": "b4-correct-policy",
        "instructions": list(POLICY_LINES),
        "policy_hash": hash_json(list(POLICY_LINES)),
        "factual_operations": [],
    }
