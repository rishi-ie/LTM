from parasite_l10_1.compiler import _parse_bool
from parasite_l10_1.contracts import BenchmarkQuestion
from parasite_l10_1.field import build_knowledge
from parasite_l10_1.policy import compile_policy
from parasite_l10_1.runtime import solve_question


def test_false_is_distinct_from_unknown():
    bodies, manifest = build_knowledge()
    policy = compile_policy("boolean", manifest)
    question = BenchmarkQuestion("q", "boolean", "not ( True ) is\n(A) True\n(B) False", (), manifest)
    result = solve_question(question, bodies, policy)
    assert result.selected_choice == "B"
    assert result.state.atom_states[0].unknown_activation == 0.0


def test_boolean_precedence_and_monotonic_objective():
    assert _parse_bool("True or False and False")[0] == "or"
    bodies, manifest = build_knowledge()
    question = BenchmarkQuestion("q", "boolean", "True or False and False is\n(A) True\n(B) False", (), manifest)
    result = solve_question(question, bodies, compile_policy("boolean", manifest))
    objectives = [item.objective for item in result.trajectory]
    assert objectives == sorted(objectives, reverse=True)
