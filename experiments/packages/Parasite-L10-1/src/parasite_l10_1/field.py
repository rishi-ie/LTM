from __future__ import annotations

from .contracts import BenchmarkKnowledgeBody, digest

_OPS = {
    "boolean": ("true", "false", "not", "and", "or", "grouping"),
    "tracking": ("assignment", "identity", "swap", "persistence", "uniqueness"),
    "deduction": ("before_after", "ordinal", "transitivity", "uniqueness"),
}


def build_knowledge() -> tuple[tuple[BenchmarkKnowledgeBody, ...], str]:
    bodies = tuple(
        BenchmarkKnowledgeBody(f"{family}:{operation}", family, operation)
        for family, operations in _OPS.items()
        for operation in operations
    )
    return bodies, digest(tuple(body.semantic_hash for body in bodies))
