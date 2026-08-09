from __future__ import annotations

from .contracts import BenchmarkKnowledgeBody, digest

_OPERATIONS = {
    "boolean": ("constant", "negation", "conjunction", "disjunction", "parentheses", "truth_table"),
    "shuffle": (
        "initial_assignment",
        "swap",
        "persistence",
        "unique_position",
        "identity",
        "final_assignment",
    ),
    "logic": (
        "before",
        "after",
        "immediately_before",
        "adjacent",
        "first_last",
        "transitivity",
        "antisymmetry",
        "unique_position",
        "candidate_violation",
    ),
}


def build_knowledge() -> tuple[tuple[BenchmarkKnowledgeBody, ...], str]:
    bodies = tuple(
        BenchmarkKnowledgeBody(
            f"{family}-{operation}", family, "l10-knowledge-v1", ("fact",), "fact", operation
        )
        for family, operations in _OPERATIONS.items()
        for operation in operations
    )
    if len(bodies) > 128:
        raise ValueError("KNOWLEDGE_BODY_CAP")
    return bodies, digest([{"id": body.body_id, "hash": body.semantic_hash} for body in bodies])


def operations_for(bodies: tuple[BenchmarkKnowledgeBody, ...], family: str) -> frozenset[str]:
    return frozenset(body.operation for body in bodies if body.family == family)
