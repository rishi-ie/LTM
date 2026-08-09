from __future__ import annotations

import hashlib
from itertools import pairwise

import pytest
from parasite_l9.contracts import Prompt, SignedLiteral
from parasite_l9.evaluator import verify_result
from parasite_l9.field import build_reality
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy


def _fixture():
    atoms, factors, _ = build_reality("standard", 1234)
    seed = hashlib.sha256(b"1234:seed").hexdigest()[:24]
    target = hashlib.sha256(b"1234:query:20").hexdigest()[:24]
    return atoms, factors, Prompt("p", "standard", "global", None, (SignedLiteral(seed, 1),), target)


def test_policy_is_compositional_and_order_invariant() -> None:
    left = compile_policy("Prefer audited sources by factor 1.5. Use source authority instead of record count.")
    right = compile_policy("Use source authority instead of record count. Prefer audited sources by factor 1.5.")
    assert left.policy_hash == right.policy_hash
    assert len(left.instructions) == 2


@pytest.mark.parametrize("text", ["prefer unknown answer by factor 2.0", "use route body 123", "arbitrary code"])
def test_policy_rejects_unsafe_language(text: str) -> None:
    with pytest.raises(ValueError):
        compile_policy(text)


def test_policy_is_not_a_field_mutation_and_is_reality_bound() -> None:
    atoms, factors, prompt = _fixture()
    before = tuple(factors)
    result = solve(atoms, factors, prompt, compile_policy("Prefer audited sources by factor 1.5."))
    assert result.factual_operations == ()
    assert factors == before
    wrong_reality = Prompt("wrong", "other", "global", None, prompt.assumptions, prompt.query_expression)
    with pytest.raises(ValueError, match="NO_COMPATIBLE_FACTORS"):
        solve(atoms, factors, wrong_reality, compile_policy("Prefer audited sources by factor 1.5."))


def test_signed_multihop_winner_reverses() -> None:
    atoms, factors, prompt = _fixture()
    positive = solve(atoms, factors, prompt, compile_policy("Prefer audited sources by factor 1.5."))
    negative = solve(atoms, factors, prompt, compile_policy("Prefer community sources by factor 1.5."))
    assert positive.disposition == "candidate" and positive.selected_literal is not None and positive.selected_literal.polarity == 1
    assert negative.disposition == "candidate" and negative.selected_literal is not None and negative.selected_literal.polarity == -1


def test_one_sweep_cannot_cross_twenty_hops() -> None:
    atoms, factors, prompt = _fixture()
    result = solve(atoms, factors, prompt, compile_policy("Prefer audited sources by factor 1.5."), maximum_sweeps=1)
    assert result.disposition == "incomplete_equilibrium"
    assert result.selected_literal is None


def test_objective_is_recomputed_and_nonincreasing() -> None:
    atoms, factors, prompt = _fixture()
    result = solve(atoms, factors, prompt, compile_policy("Prefer audited sources by factor 1.5."))
    objectives = [step.objective for step in result.trajectory]
    assert objectives and all(left + 1e-10 >= right for left, right in pairwise(objectives))
    assert objectives[-1] < objectives[0]
    assert result.residual <= 1e-8


def test_independent_full_state_replay() -> None:
    atoms, factors, prompt = _fixture()
    policy = compile_policy("Return alternatives when support differs by at most 0.10.")
    result = solve(atoms, factors, prompt, policy)
    check = verify_result(result, atoms, factors, prompt, policy)
    assert check["verified"] is True


def test_storage_order_is_semantically_invariant() -> None:
    atoms, factors, prompt = _fixture()
    policy = compile_policy("Prefer audited sources by factor 1.5.")
    left = solve(atoms, factors, prompt, policy)
    right = solve(atoms, tuple(reversed(factors)), prompt, policy)
    assert left.selected_literal == right.selected_literal
    assert left.disposition == right.disposition
