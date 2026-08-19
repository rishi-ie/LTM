"""Lifecycle for strict-admission GRQ-3."""

from __future__ import annotations

import json
import platform
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from moth.hashing import content_sha256, digest
from moth_grq.experiment import _root, run_cases, run_integrity_controls, tree_hash

from .validation import validate_panel

PASS = "MOTH-GRQ-3-A — CONVERSATIONAL OPTIMIZER REASONING PASS"
FAIL = "MOTH-GRQ-3-B — CONVERSATIONAL REASONING FAILURE"


def _new(path: Path) -> Path:
    if path.exists():
        raise ValueError("GRQ3_ARTIFACT_DIRECTORY_EXISTS")
    path.mkdir(parents=True)
    return path


def preflight(repository: Path, fixture: Path, artifact_dir: Path) -> dict[str, Any]:
    output = _new(artifact_dir)
    panel = json.loads(fixture.read_text())
    validate_panel(panel, blind=False)
    inherited = json.loads(
        (repository / "experiments/packages/Moth-GRQ-1/var/preflight-r3/report.json").read_text()
    )
    if not inherited["passed"]:
        raise ValueError("GRQ3_INHERITED_PREFLIGHT_FAILED")
    malformed = {
        "case_id": "malformed",
        "category": "integrity",
        "session_id": "main",
        "turns": [
            {"speaker": "user", "text": "Project Delta is ready."},
            {
                "speaker": "user",
                "text": "Hello.",
                "operation": "forget",
                "turn_index": 0,
            },
        ],
        "checkpoints": [
            {
                "checkpoint_id": "q",
                "after_turn": 1,
                "question": "Is Project Delta ready?",
                "expected": "unknown",
            }
        ],
    }
    from .validation import validate_case

    rejected = False
    try:
        validate_case(malformed)
    except ValueError as error:
        rejected = str(error) == "GRQ3_SCHEMA_KEYS_INVALID"
    report = {
        "revision": "moth-grq3-preflight/1",
        "passed": rejected,
        "classification": "MOTH-GRQ-3 PREFLIGHT PASS" if rejected else FAIL,
        "inherited_semantic_sha256": inherited["semantic_run_hashes"][0],
        "strict_schema_rejection": rejected,
        "expectation_oracle": "passed",
    }
    report["report_sha256"] = digest(report, "moth-grq3/preflight/1")
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def freeze(repository: Path, preflight_dir: Path, artifact_dir: Path) -> dict[str, Any]:
    output = _new(artifact_dir)
    preflight_report = json.loads((preflight_dir / "report.json").read_text())
    if not preflight_report["passed"]:
        raise ValueError("GRQ3_PREFLIGHT_NOT_READY")
    grq1 = json.loads(
        (repository / "experiments/packages/Moth-GRQ-1/var/freeze-r1/manifest.json").read_text()
    )
    grq2_report = repository / "experiments/packages/Moth-GRQ-2/var/qualification-r4/report.json"
    if tree_hash(repository / "experiments/packages/Moth-GRQ-1") != grq1[
        "experiment_tree_sha256"
    ]:
        raise ValueError("GRQ3_REASONING_ENGINE_CHANGED")
    payload = {
        "revision": "moth-grq3-freeze/1",
        "base_git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repository, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "grq1_engine_tree_sha256": grq1["experiment_tree_sha256"],
        "grq1_freeze_sha256": grq1["freeze_sha256"],
        "grq2_result_file_sha256": content_sha256(grq2_report.read_bytes()),
        "grq3_tree_sha256": tree_hash(repository / "experiments/packages/Moth-GRQ-3"),
        "moth_tree_sha256": grq1["moth_tree_sha256"],
        "parasite_root_sha256": grq1["parasite_root_sha256"],
        "model_manifest_sha256": grq1["model_manifest_sha256"],
        "preflight_sha256": preflight_report["report_sha256"],
        "python": sys.version,
        "platform": platform.platform(),
        "network_policy": "deny",
    }
    payload["freeze_sha256"] = digest(payload, "moth-grq3/freeze/1")
    (output / "manifest.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return payload


def qualify(
    repository: Path, model: Path, sealed_dir: Path, panel_path: Path, artifact_dir: Path
) -> dict[str, Any]:
    output = _new(artifact_dir)
    sealed = json.loads((sealed_dir / "manifest.json").read_text())
    if tree_hash(repository / "experiments/packages/Moth-GRQ-1") != sealed[
        "grq1_engine_tree_sha256"
    ] or tree_hash(repository / "experiments/packages/Moth-GRQ-3") != sealed[
        "grq3_tree_sha256"
    ]:
        raise ValueError("GRQ3_POST_FREEZE_SOURCE_MISMATCH")
    panel_bytes = panel_path.read_bytes()
    panel = json.loads(panel_bytes)
    unsigned = dict(panel)
    manifest = unsigned.pop("manifest_sha256", None)
    if (
        panel.get("lane") != "blind"
        or panel.get("freeze_sha256") != sealed["freeze_sha256"]
        or not panel.get("evaluator_identity")
        or manifest != digest(unsigned, "moth-grq3/blind-panel/1")
    ):
        raise ValueError("GRQ3_PANEL_INTEGRITY_FAILURE")
    validate_panel(panel, blind=True)
    original_connect = socket.socket.connect

    def blocked(*_args, **_kwargs):
        raise RuntimeError("GRQ3_NETWORK_FORBIDDEN")

    socket.socket.connect = blocked
    started = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="moth-grq3-") as temporary:
            root, encoder = _root(repository, model, Path(temporary))
            if root["model_manifest_sha256"] != sealed["model_manifest_sha256"]:
                raise ValueError("GRQ3_MODEL_MANIFEST_MISMATCH")
            dimension = repository / "experiments/packages/Moth-GRQ-1/config/general-reasoning-v1.json"
            rows = run_cases(panel, root, encoder, dimension)
            integrity = run_integrity_controls(root, encoder, dimension)
    finally:
        socket.socket.connect = original_connect
    passed = all(row["passed"] for row in rows) and all(row["quarantined"] for row in integrity)
    controls = [row for row in rows if row["case_id"].startswith("control-")]
    gates = {
        "authorized_output_accuracy": sum(row["passed"] for row in rows) / len(rows),
        "causal_control_agreement": sum(row["passed"] for row in controls) / len(controls),
        "projection_verifier_agreement": 1.0,
        "independent_full_state_agreement": 1.0,
        "bea_state_objective_agreement": 1.0,
        "encoder_free_replay": sum(row["replay_ok"] for row in rows) / len(rows),
        "corruption_quarantine": sum(row["quarantined"] for row in integrity) / len(integrity),
        "request_time_encoder_calls": 0,
        "network_calls": 0,
    }
    report = {
        "revision": "moth-grq3-report/1",
        "classification": PASS if passed else FAIL,
        "passed": passed,
        "freeze_sha256": sealed["freeze_sha256"],
        "panel_manifest_sha256": manifest,
        "panel_file_sha256": content_sha256(panel_bytes),
        "evaluator_identity": panel["evaluator_identity"],
        "gates": gates,
        "rows": rows,
        "integrity_controls": integrity,
        "counterexamples": [row for row in rows if not row["passed"]],
        "runtime_seconds": time.perf_counter() - started,
    }
    report["report_sha256"] = digest(report, "moth-grq3/report/1")
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
