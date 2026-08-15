from __future__ import annotations

from pathlib import Path

from parasite_v1.benchmark import (
    ROOT_V3,
    ROOT_V4,
    ROOT_V7,
    frontier_8,
    minimap_3lane,
    multihop,
    run_frontier_offline,
    run_minimap_3lane_offline,
    run_offline,
)
from parasite_v1.contracts import RootProgram


def test_multihop_smoke_certifies_supported_and_over_limit_depths(tmp_path) -> None:
    root = RootProgram.load(ROOT_V3)
    offline = run_offline(root, repetitions=1)
    assert offline["passed"]
    assert offline["metrics"]["case_count"] == 24
    assert offline["metrics"]["supported_exact_path_rate"] == 1.0
    assert offline["metrics"]["over_limit_abstention_rate"] == 1.0
    assert offline["metrics"]["optimizer_oracle_agreement"] == 1.0
    assert offline["metrics"]["over_limit_oracle_abstention_agreement"] == 1.0
    report = multihop(Path(tmp_path), authorize_cost=False, repetitions=1)
    assert report["passed"]
    assert report["benchmark_status"] == "unverified_live"
    assert report["live"]["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]


def test_frontier_benchmark_runs_24_positive_cases_and_negatives(tmp_path) -> None:
    root = RootProgram.load(ROOT_V4)
    offline = run_frontier_offline(root, repetitions=1)
    assert offline["passed"]
    assert offline["metrics"]["positive_case_count"] == 24
    assert offline["metrics"]["exact_path_rate"] == 1.0
    assert offline["metrics"]["two_window_rate"] == 1.0
    report = frontier_8(Path(tmp_path), authorize_cost=False, repetitions=1)
    assert report["passed"] and report["benchmark_status"] == "unverified_live"


def test_minimap_three_lane_quick_uses_real_sparse_artifacts(tmp_path) -> None:
    root = RootProgram.load(ROOT_V7)
    assert root.field_limit == 10_000
    assert root.minimap_value("active_window_limit") == 32
    offline = run_minimap_3lane_offline(Path(tmp_path) / "offline", profile="quick")
    assert offline["passed"]
    assert offline["metrics"]["case_count"] == 12
    assert offline["metrics"]["maximum_vector_loads"] <= 32
    assert all(rate == 1.0 for rate in offline["metrics"]["lane_pass_rates"].values())
    report = minimap_3lane(Path(tmp_path) / "report", profile="quick", authorize_cost=False)
    assert not report["passed"] and report["benchmark_status"] == "not_working"
    assert report["live"]["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]
