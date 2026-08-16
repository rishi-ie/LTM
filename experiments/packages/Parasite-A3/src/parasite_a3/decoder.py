from __future__ import annotations

from .contracts import A3Result, RetrievedSource


def retrieved_result(sources: tuple[RetrievedSource, ...]) -> A3Result:
    return A3Result("semantic", sources, verification_status="not_authorized", abstention_reason="SEMANTIC_RETRIEVAL_ONLY")


def refused_similarity(sources: tuple[RetrievedSource, ...]) -> A3Result:
    return A3Result("semantic", sources, verification_status="refused", abstention_reason="SIMILARITY_IS_NOT_ENTAILMENT")


def render(result: A3Result) -> str:
    if result.verified_conclusion:
        return f"Verified conclusion: {result.verified_conclusion}."
    if result.retrieved_sources:
        return "Relevant records were found, but no conclusion was verified."
    return "No relevant records were found."
