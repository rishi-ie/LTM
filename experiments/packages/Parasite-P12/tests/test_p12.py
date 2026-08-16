import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
WORKSPACE = ROOT / "var" / "p12-r1"


def read(name):
    return json.loads((WORKSPACE / name).read_text())


def test_frozen_generation_and_exact_units():
    preflight = read("field-preflight.json")
    assert preflight["generation_matches_expected"] is True
    assert preflight["units_match_expected"] is True
    assert preflight["canonical_units"] == 8192


def test_field_is_not_mutated_and_factor_boundary_is_visible():
    preflight = read("field-preflight.json")
    verification = read("verification.json")
    assert preflight["field_mutation_allowed"] is False
    assert verification["field_hashes_unchanged"] is True
    assert preflight["persisted_factors"] == 0
    assert preflight["persisted_ports"] == 0


def test_diagnostic_ceiling_and_actual_multihop_are_separate():
    report = read("report.json")
    assert report["diagnostic_ceiling_multi_hop_accuracy"] == 1.0
    assert report["actual_multi_hop_accuracy"] == 0.0
    assert report["whole_current_field_verdict"] == "P12-F"


def test_controls_fail_closed():
    controls = read("controls.json")
    assert controls["field_mutation"] == 0
    assert controls["wrong_reality_visible"] == 0
    assert controls["forged_certificate"] == "rejected"
    assert controls["decoder_added_claim"] == "rejected"


def test_prompt_panel_is_complete_and_separated():
    public = read("prompt-public.jsonl")
    gold = read("prompt-evaluator-gold.jsonl")
    assert len(public) == len(gold) == 40
    assert {item["case_id"] for item in public} == {item["case_id"] for item in gold}
    assert all("expected_disposition" not in item for item in public)
