from __future__ import annotations

from pathlib import Path

from parasite_l11.experiment import _canonical, _slots, _split, build_fixtures


def test_canonical_text_stays_inside_l9_grammar() -> None:
    assert _canonical("source_multiplier", {"class": "audited", "factor": 1.5}) == "Prefer audited sources by factor 1.50."
    assert _slots("path_decay", "Reduce support by 0.90 for each reasoning hop") == {"decay": 0.9}


def test_policy_is_limited_to_four_clauses() -> None:
    assert len(_split("One. Two. Three. Four.")) == 4


def test_fixture_panel_has_the_registered_shape(tmp_path: Path) -> None:
    manifest = build_fixtures(tmp_path)
    assert manifest["development_cases"] == 96
    assert manifest["locked_cases"] == 80
    assert manifest["locked_valid"] == 48
    assert manifest["locked_invalid"] == 32
