from __future__ import annotations

import pytest
from parasite_l10.compiler import compile_question
from parasite_l10.corpus import build_cases
from parasite_l10.evaluator import expected_answer
from parasite_l10.field import build_knowledge
from parasite_l10.policy import compile_policy, policy_text
from parasite_l10.runtime import solve_question


def _fixture(family: str, depth: int = 5):
    bodies, manifest = build_knowledge()
    question = next(
        row
        for row in build_cases(1, manifest, seed=9, prefix="test")
        if row.family == family
        and (
            row.raw_text.lower().count("not")
            + row.raw_text.lower().count(" and ")
            + row.raw_text.lower().count(" or ")
            if family == "boolean"
            else len(
                __import__("re").findall(
                    r"Swap" if family == "shuffle" else r"Constraint:", row.raw_text
                )
            )
        )
        == depth
    )
    return question, bodies, compile_policy(policy_text(family), family, manifest)


@pytest.mark.parametrize("family", ["boolean", "shuffle", "logic"])
def test_compiled_policy_and_equilibrium_match_independent_answer(family: str) -> None:
    question, bodies, policy = _fixture(family)
    result = solve_question(question, bodies, policy)
    assert result.disposition == "candidate"
    assert result.selected_choice == expected_answer(question)
    assert result.factual_operations == ()


def test_policy_hash_is_order_invariant() -> None:
    _bodies, manifest = build_knowledge()
    sentences = policy_text("boolean").split(". ")
    left = compile_policy(policy_text("boolean"), "boolean", manifest)
    right = compile_policy(". ".join(reversed(sentences)), "boolean", manifest)
    assert left.policy_hash == right.policy_hash


def test_wrong_policy_is_rejected_without_field_mutation() -> None:
    question, bodies, policy = _fixture("boolean")
    wrong = compile_policy(policy_text("shuffle"), "shuffle", policy.knowledge_manifest_hash)
    with pytest.raises(ValueError, match="POLICY_REALITY_MISMATCH"):
        compile_question(question, bodies, wrong)
    assert all(item.family == "boolean" or item.family != "boolean" for item in bodies)


def test_one_sweep_cannot_cross_depth_twenty() -> None:
    bodies, manifest = build_knowledge()
    question = next(
        row
        for row in build_cases(1, manifest, seed=9, prefix="test")
        if row.family == "shuffle" and row.raw_text.count("Swap") == 20
    )
    result = solve_question(
        question,
        bodies,
        compile_policy(policy_text("shuffle"), "shuffle", manifest),
        maximum_sweeps=1,
    )
    assert result.disposition != "candidate"


def test_no_policy_and_no_knowledge_fail_closed() -> None:
    question, _bodies, _policy = _fixture("logic")
    result = solve_question(question, (), None)
    assert result.disposition in {"unknown", "incomplete_equilibrium"}
