from __future__ import annotations

import json

from parasite_scale.axes import AXES, get_axis
from parasite_scale.fit import fit_scaling
from parasite_scale.runner import build_axis, freeze_all, run_axis, universal_design


def test_s_series_has_all_isolated_dimensions():
    assert [axis.experiment_id for axis in AXES] == [f"S{index}" for index in range(1, 17)]
    assert get_axis("s06").slug == "relational-depth"
    assert get_axis("S16").mode == "universal"


def test_local_fit_reports_power_growth():
    result = fit_scaling([1, 2, 4, 8, 16], [1, 4, 16, 64, 256], "latency")
    assert result.selected_model == "power_law"
    assert result.local_elasticities == (2.0, 2.0, 2.0, 2.0)


def test_write_once_depth_measurement_has_separate_gold(tmp_path):
    workspace = tmp_path / "s06-r1"
    axis = get_axis("S6")
    build_axis(axis, workspace)
    report = run_axis(axis, workspace, repetitions=1, warmups=0)
    assert report["classification"].startswith("S6-A")
    assert report["authoritative"] is True
    public = (workspace / "public-cases.jsonl").read_text()
    gold = (workspace / "evaluator-gold.jsonl").read_text()
    assert '"disposition"' not in public
    assert '"disposition"' in gold
    assert json.loads((workspace / "verification.json").read_text())["runtime_gold_reads"] == 0


def test_universal_design_is_deterministic_and_has_32_points():
    first = universal_design()
    assert first == universal_design()
    assert len(first) == 32
    assert {row["design_point"] for row in first} == set(range(1, 33))


def test_freeze_refuses_missing_and_binds_axis_manifest(tmp_path):
    root = tmp_path / "all"
    axis = get_axis("S1")
    build_axis(axis, root / "s01-r1")
    try:
        freeze_all(root)
    except ValueError as error:
        assert str(error) == "MISSING_AXIS_MANIFEST:S2"
    else:
        raise AssertionError("missing axis manifest was accepted")
