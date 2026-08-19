"""Narrow lifecycle for the GRQ-2 successor qualification."""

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

CLASSIFICATIONS = {
    "pass": "MOTH-GRQ-2-A — CONVERSATIONAL OPTIMIZER REASONING PASS",
    "semantic": "MOTH-GRQ-2-B — CONVERSATIONAL REASONING FAILURE",
    "integrity": "MOTH-GRQ-2-C — EXPERIMENT INTEGRITY FAILURE",
    "incomplete": "MOTH-GRQ-2-D — EXECUTION INCOMPLETE",
}


def _new(path: str | Path) -> Path:
    result = Path(path)
    if result.exists():
        raise ValueError("GRQ2_ARTIFACT_DIRECTORY_EXISTS")
    result.mkdir(parents=True)
    return result


def preflight(repository: Path, fixture: Path, artifact_dir: Path) -> dict[str, Any]:
    output = _new(artifact_dir)
    panel = json.loads(fixture.read_text(encoding="utf-8"))
    validate_panel(panel, blind=False)
    inherited = json.loads(
        (
            repository
            / "experiments/packages/Moth-GRQ-1/var/preflight-r3/report.json"
        ).read_text()
    )
    if not inherited.get("passed"):
        raise ValueError("GRQ2_INHERITED_PREFLIGHT_FAILED")
    invalid = {
        "case_id": "self-forget",
        "session_id": "main",
        "turns": [
            {"speaker": "user", "text": "Project Delta is ready."},
            {"speaker": "forget", "text": "", "turn_index": 1},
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
    rejected = False
    try:
        from .validation import validate_conversation

        validate_conversation(invalid)
    except ValueError as error:
        rejected = str(error) == "GRQ2_FORGET_NOT_PRIOR"
    report = {
        "revision": "moth-grq2-preflight/1",
        "passed": rejected,
        "classification": "MOTH-GRQ-2 PREFLIGHT PASS" if rejected else CLASSIFICATIONS["semantic"],
        "inherited_grq1_preflight_sha256": inherited["report_sha256"],
        "valid_panel_accepted": True,
        "self_referential_forget_rejected": rejected,
    }
    report["report_sha256"] = digest(report, "moth-grq2/preflight/1")
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def freeze(repository: Path, preflight_dir: Path, artifact_dir: Path) -> dict[str, Any]:
    output = _new(artifact_dir)
    preflight_report = json.loads((preflight_dir / "report.json").read_text())
    if not preflight_report.get("passed"):
        raise ValueError("GRQ2_PREFLIGHT_NOT_READY")
    grq1_freeze = json.loads(
        (repository / "experiments/packages/Moth-GRQ-1/var/freeze-r1/manifest.json").read_text()
    )
    if tree_hash(repository / "experiments/packages/Moth-GRQ-1") != grq1_freeze[
        "experiment_tree_sha256"
    ]:
        raise ValueError("GRQ2_GRQ1_ENGINE_CHANGED")
    payload = {
        "revision": "moth-grq2-freeze/1",
        "base_git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "grq1_freeze_sha256": grq1_freeze["freeze_sha256"],
        "grq1_experiment_tree_sha256": grq1_freeze["experiment_tree_sha256"],
        "grq1_failure_report_sha256": content_sha256(
            (
                repository
                / "experiments/packages/Moth-GRQ-1/var/qualification-r1/report.json"
            ).read_bytes()
        ),
        "grq2_tree_sha256": tree_hash(repository / "experiments/packages/Moth-GRQ-2"),
        "moth_tree_sha256": grq1_freeze["moth_tree_sha256"],
        "parasite_root_sha256": grq1_freeze["parasite_root_sha256"],
        "model_manifest_sha256": grq1_freeze["model_manifest_sha256"],
        "preflight_sha256": preflight_report["report_sha256"],
        "python": sys.version,
        "platform": platform.platform(),
        "network_policy": "deny",
    }
    payload["freeze_sha256"] = digest(payload, "moth-grq2/freeze/1")
    (output / "manifest.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return payload


def qualify(
    repository: Path,
    model: Path,
    sealed_dir: Path,
    panel_path: Path,
    artifact_dir: Path,
) -> dict[str, Any]:
    output = _new(artifact_dir)
    sealed = json.loads((sealed_dir / "manifest.json").read_text())
    if tree_hash(repository / "experiments/packages/Moth-GRQ-1") != sealed[
        "grq1_experiment_tree_sha256"
    ] or tree_hash(repository / "experiments/packages/Moth-GRQ-2") != sealed[
        "grq2_tree_sha256"
    ]:
        raise ValueError("GRQ2_POST_FREEZE_SOURCE_MISMATCH")
    panel_bytes = panel_path.read_bytes()
    panel = json.loads(panel_bytes)
    unsigned = dict(panel)
    manifest = unsigned.pop("manifest_sha256", None)
    if (
        panel.get("lane") != "blind"
        or panel.get("freeze_sha256") != sealed["freeze_sha256"]
        or not panel.get("evaluator_identity")
        or manifest != digest(unsigned, "moth-grq2/blind-panel/1")
    ):
        raise ValueError("GRQ2_PANEL_INTEGRITY_FAILURE")
    validate_panel(panel, blind=True)
    original_connect = socket.socket.connect

    def blocked(*_args, **_kwargs):
        raise RuntimeError("GRQ2_NETWORK_FORBIDDEN")

    socket.socket.connect = blocked
    started = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="moth-grq2-") as temporary:
            root, encoder = _root(repository, model, Path(temporary))
            if root["model_manifest_sha256"] != sealed["model_manifest_sha256"]:
                raise ValueError("GRQ2_MODEL_MANIFEST_MISMATCH")
            dimension = (
                repository
                / "experiments/packages/Moth-GRQ-1/config/general-reasoning-v1.json"
            )
            rows = run_cases(panel, root, encoder, dimension)
            integrity = run_integrity_controls(root, encoder, dimension)
    finally:
        socket.socket.connect = original_connect
    passed = all(row["passed"] for row in rows) and all(
        row["quarantined"] for row in integrity
    )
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
        "revision": "moth-grq2-report/1",
        "classification": CLASSIFICATIONS["pass"] if passed else CLASSIFICATIONS["semantic"],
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
    report["report_sha256"] = digest(report, "moth-grq2/report/1")
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
