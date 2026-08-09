from __future__ import annotations

import json
import shutil
import tomllib
from pathlib import Path

from ltm import audit

ROOT = Path(__file__).resolve().parents[2]


def test_experiment_registry_is_complete_and_unique():
    registry = json.loads((ROOT / "docs/experiments/registry.json").read_text())
    rows = registry["experiments"]
    identifiers = [row["experiment_id"] for row in rows]
    assert len(identifiers) == len(set(identifiers))
    assert {row["status"] for row in rows} <= set(registry["status_values"])
    assert all(audit._REGISTRY_KEYS <= row.keys() for row in rows)
    for row in rows:
        for key in (
            "package_path",
            "test_path",
            "config_path",
            "specification_path",
            "report_path",
        ):
            if row[key] is not None:
                assert (ROOT / row[key]).exists(), (row["experiment_id"], key)


def test_experiment_summary_and_chain_cover_registry():
    result = audit._registry_audit(ROOT)
    assert result["count"] == 75
    assert result["summary_missing_ids"] == []
    assert result["chain_inconsistencies"] == []


def test_component_internals_has_all_required_components():
    result = audit._registry_audit(ROOT)
    assert result["missing_component_headings"] == []
    assert result["missing_maturity_labels"] == []


def test_architecture_manifest_matches_normative_inputs():
    assert audit._lock_mismatches(ROOT) == []


def test_post_transformer_policy_boundary_is_explicit_and_l8_l9_are_bounded():
    lock = (ROOT / "docs/architecture/architecture-lock-v1.md").read_text()
    config = json.loads((ROOT / "configs/ltm-architecture-v1.json").read_text())
    registry = json.loads((ROOT / "docs/experiments/registry.json").read_text())
    assert "LTM-ARCH-1.3" in lock
    assert "post-transformer" in lock
    assert config["architecture_class"] == "post_transformer_energy_based_latent"
    assert config["transformer_dependency_policy"]["verification"] == "transformer_independent"
    assert not config["transformer_dependency_policy"]["hidden_state_attention_logits_are_reasoning_authority"]
    l8 = next(row for row in registry["experiments"] if row["experiment_id"] == "L8")
    l9 = next(row for row in registry["experiments"] if row["experiment_id"] == "L9")
    assert l8["status"] == "DEVELOPMENT_ONLY"
    assert l8["authority_level"] == "development"
    assert l9["status"] == "CONTROLLED_PASS"
    assert config["policy_compiler"]["factual_operations"] is False
    assert config["policy_equilibrium_evidence"]["objective_agreement"] == 1.0


def test_l9_policy_evidence_is_present_and_remains_bounded():
    mother = (ROOT / "docs/architecture/mother-architecture.md").read_text()
    components = (ROOT / "docs/architecture/component-internals.md").read_text()
    boundary = (ROOT / "docs/architecture/evidence-boundary.md").read_text()
    assert "### 15.7 L9 reasoning-policy overlay" in mother
    assert "### 1.3.1 Controlled reasoning-policy compiler" in components
    assert "### 3.15.1 L9 policy-conditioned fixed law" in components
    assert "L9 does not establish arbitrary natural-language instructions" in boundary


def test_post_l9_reconciliation_remains_conservative():
    registry = json.loads((ROOT / "docs/experiments/registry.json").read_text())
    rows = {row["experiment_id"]: row for row in registry["experiments"]}
    summary = (ROOT / "docs/experiments/series-summary.md").read_text()
    boundary = (ROOT / "docs/architecture/evidence-boundary.md").read_text()
    assert rows["L10.1"]["status"] == "DEVELOPMENT_ONLY"
    assert rows["L9"]["successor"] == "L10"
    assert rows["L10"]["successor"] == "L10.1"
    assert {f"S{number}" for number in range(1, 17)} <= rows.keys()
    assert all(rows[f"S{number}"]["status"] == "DEVELOPMENT_ONLY" for number in range(1, 17))
    assert all(rows[item]["status"] == "FAILED" for item in ("B1", "B2", "B3"))
    assert "19 incorrect authorized answers" in summary
    assert "B1–B3 are negative ARC-style development results" in boundary
    assert "no authoritative measurements" in boundary
    assert "not benchmark mastery" in boundary


def test_architecture_manifest_detects_changed_input(tmp_path: Path):
    for relative in audit._LOCK_FILES:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    audit.write_architecture_manifest(tmp_path)
    assert audit._lock_mismatches(tmp_path) == []
    lock = tmp_path / "docs/architecture/architecture-lock-v1.md"
    lock.write_text(lock.read_text() + "\nchanged\n")
    assert str(audit._LOCK_FILES[0]) in audit._lock_mismatches(tmp_path)


def test_python_metadata_and_lock_are_canonical():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert metadata["project"]["name"] == "latent-topology-models"
    assert metadata["project"]["requires-python"] == ">=3.11,<3.12"
    lock = (ROOT / "requirements/py311-macos.lock").read_text()
    assert "git+" not in lock
    assert "file:" not in lock
    assert "-e " not in lock
    assert "ltm-poc" not in lock
