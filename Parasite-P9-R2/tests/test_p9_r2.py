from parasite_p9_r2.corpus import build_capacity_cases, build_long_chain
from parasite_p9_r2.runner import evaluate_case


def test_capacity_shape():
    assert len(build_capacity_cases()) == 324

def test_mixed_case_replays():
    row = evaluate_case(next(c for c in build_capacity_cases() if c.family == "mixed" and c.depth == 40))
    assert row["accuracy"] and row["state_agreement"] and row["objective_agreement"]

def test_linear_1024():
    row = evaluate_case(build_long_chain(1024))
    assert row["accuracy"] and row["state_agreement"]
