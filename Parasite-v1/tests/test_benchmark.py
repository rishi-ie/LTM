from __future__ import annotations

from pathlib import Path

from parasite_v1.benchmark import (
    ROOT_V3,
    ROOT_V4,
    frontier_8,
    multihop,
    run_frontier_offline,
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
