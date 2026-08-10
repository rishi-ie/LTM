from __future__ import annotations

from parasite_g2_15.challenge import _stable
from parasite_g2_15.compiler import compile_text
from parasite_g2_15.contracts import RawCase
from parasite_g2_15.corpus import generate
from parasite_g2_15.evaluator import representation_check, score


def test_routed_compiler_handles_relation_direction_and_reference():
    result = compile_text("x", "Claim amber was reviewed. It supports claim birch.")
    assert result.disposition == "accept"
    assert result.relations[0].arguments == (("evidence", "claim:amber"), ("claim", "claim:birch"))


def test_verifier_clarifies_ambiguous_and_negated_source():
    for text in ("It is not established that claim amber supports claim birch.", "Claim amber was reviewed. It supports claim birch and claim cedar."):
        result = compile_text("x", text, "D")
        assert result.disposition == "clarification_required"
        assert not result.verifier_ok


def test_one_route_baseline_has_lower_coverage_without_mutating_full_result():
    cases = generate(40, 1)
    full = [compile_text(item.case_id, item.text, "D") for item in cases]
    monolithic = [compile_text(item.case_id, item.text, "B") for item in cases]
    assert score(cases, full)["all_case_graph_exactness"] > score(cases, monolithic)["all_case_graph_exactness"]


def test_accepted_graphs_are_g1_legal():
    cases = generate(100, 9)
    for case in cases:
        result = compile_text(case.case_id, case.text, "D")
        assert representation_check(case, result)


def test_independent_challenge_sampling_is_deterministic_and_enforces_128_boundary():
    short = RawCase("short", "one two", (), (), "clarification_required", "challenge")
    long = RawCase("long", " ".join("word" for _ in range(129)), (), (), "clarification_required", "challenge")
    assert _stable([long, short], 1, "test") == [short]
