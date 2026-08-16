from __future__ import annotations

import json
from pathlib import Path

import pytest

from parasite_v1.contracts import (
    CanonicalGroundedResult,
    RootProgram,
    SourceEnvelope,
    digest,
)

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V4 = Path(__file__).resolve().parents[1] / "config" / "root-v4.json"
ROOT_V12 = Path(__file__).resolve().parents[1] / "config" / "root-v12.json"
ROOT_V17 = Path(__file__).resolve().parents[1] / "config" / "root-v17.json"
ROOT_V18 = Path(__file__).resolve().parents[1] / "config" / "root-v18.json"


def test_root_is_frozen_and_hashes_canonically() -> None:
    root = RootProgram.load(ROOT)
    assert root.model == "MiniMax-M3"
    assert root.dimensions == 384
    assert root.sha256 == RootProgram.load(ROOT).sha256


def test_v4_frontier_root_is_frozen() -> None:
    root = RootProgram.load(ROOT_V4)
    assert root.field_limit == 32 and root.maximum_depth == 4
    assert root.frontier_value("maximum_path_length") == 8


def test_v12_m27_policy_and_minimap_root_is_frozen() -> None:
    root = RootProgram.load(ROOT_V12)
    assert root.model == "MiniMax-M2.7"
    assert root.field_limit == 10_000
    assert root.frontier_value("maximum_path_length") == 32
    assert root.minimap_value("active_window_limit") == 32
    assert "restricted_request" in root.behavior("intents")


def test_v17_reasoning_policy_root_is_frozen() -> None:
    root = RootProgram.load(ROOT_V17)
    assert root.revision == "parasite-root/vector-native-17"
    assert root.reasoning_value("revision") == "reasoning-policy-v1"
    assert root.reasoning_value("policy_weight") == 0.25


def test_v18_open_semantic_root_preserves_v17_resource_envelope() -> None:
    root = RootProgram.load(ROOT_V18)
    assert root.revision == "parasite-root/vector-native-18"
    assert root.maximum_depth == 4
    assert root.energy_value("acceptance_margin") == 0.05
    assert root.reasoning_value("policy_weight") == 0.25


def test_root_rejects_unknown_or_changed_boundary() -> None:
    value = json.loads(ROOT.read_text())
    value["unknown"] = True
    with pytest.raises(ValueError, match="ROOT_SCHEMA_INVALID"):
        RootProgram.from_dict(value)
    value.pop("unknown")
    value["field_limit"] = 257
    with pytest.raises(ValueError, match="ROOT_BOUNDARY_INVALID"):
        RootProgram.from_dict(value)
    value = json.loads(ROOT.read_text())
    value["optimizer"]["maximum_steps"] = 49
    with pytest.raises(ValueError, match="ROOT_OPTIMIZER_INVALID"):
        RootProgram.from_dict(value)


def test_public_results_reject_nonfinite_values() -> None:
    with pytest.raises(ValueError, match="RESULT_NONFINITE"):
        CanonicalGroundedResult(
            "abstain", (), (), "failure", (), (), float("nan"), 0.0,
            "1" * 64, "2" * 64, "3" * 64, "4" * 64, "5" * 64, "6" * 64,
        )


def test_source_envelope_enforces_hash_scope_and_utf8() -> None:
    source = SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="source:1", tier="weight",
        text="alpha implies beta",
    )
    assert source.text == "alpha implies beta"
    assert source.source_sha256 == digest(source.source_bytes)
    with pytest.raises(ValueError, match="SECONDARY_SESSION_REQUIRED"):
        SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id="source:2",
            tier="secondary", text="hello",
        )
