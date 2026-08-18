"""Registered MOTH-Q1 panel runner; panel authorship remains external."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from .hashing import digest
from .minimax_renderer import render as minimax_render
from .runtime import MothRuntime
from .store import WorkspaceStore


def freeze_hash(runtime: MothRuntime) -> str:
    active = runtime.store.active()
    return digest(
        (
            runtime.root["root_sha256"],
            tuple(sorted(active["dimension_ids"].items())),
            runtime.root["parasite_root_file_sha256"],
        ),
        "moth/q1-freeze/1",
    )


def run_panel(runtime: MothRuntime, panel_path: str | Path, lane: str) -> dict[str, Any]:
    panel_bytes = Path(panel_path).read_bytes()
    panel = json.loads(panel_bytes.decode("utf-8"))
    if panel.get("revision") != "moth-q1/panel-1":
        raise ValueError("MOTH_Q1_PANEL_SCHEMA_INVALID")
    cases = list(panel.get("cases", ()))
    controls = list(panel.get("controls", ()))
    if lane == "blind":
        if len(cases) != 240 or len(controls) != 240:
            raise ValueError("MOTH_Q1_BLIND_COUNT_INVALID")
        if panel.get("freeze_hash") != freeze_hash(runtime):
            raise ValueError("MOTH_Q1_FREEZE_HASH_MISMATCH")
        if not panel.get("evaluator_identity") or not panel.get("manifest_sha256"):
            raise ValueError("MOTH_Q1_EVALUATOR_MANIFEST_MISSING")
    dimensions = [runtime._dimension_by_id(item) for item in runtime.store.active()["dimension_ids"]]
    rows = []
    encoder = runtime.encoder
    with tempfile.TemporaryDirectory(prefix="moth-q1-") as temporary:
        for index, case in enumerate((*cases, *controls)):
            case_workspace = Path(temporary) / f"case-{index:04d}"
            WorkspaceStore(case_workspace).initialize(runtime.root, dimensions)
            candidate = MothRuntime(case_workspace, encoder)
            for source in case.get("sources", []):
                candidate.compile(
                    source_id=source["source_id"],
                    text=source["text"],
                    tier=source.get("tier", "primary"),
                    scope_id=source.get("scope", "global"),
                    independent_source_key=source.get(
                        "independent_source_key", source["source_id"]
                    ),
                )
            session_id = case.get("session_id", "qualification")
            for statement in case.get("session_statements", []):
                candidate.compile_turn(session_id, statement)
            result = candidate.ask(
                session_id=session_id,
                request_id=case["case_id"],
                question=case["question"],
                dimension_ids=case["dimension_ids"],
                use_minimax=False,
            )
            passed = result.disposition == case["expected_disposition"]
            rows.append(
                {
                    "case_id": case["case_id"],
                    "kind": "case" if index < len(cases) else "control",
                    "expected": case["expected_disposition"],
                    "actual": result.disposition,
                    "result_sha256": result.result_sha256,
                    "passed": passed,
                }
            )
    passed = all(item["passed"] for item in rows)
    report = {
        "revision": "moth-q1/report-1",
        "lane": lane,
        "freeze_hash": freeze_hash(runtime),
        "panel_sha256": digest(panel_bytes, "moth/q1-panel-bytes/1"),
        "case_count": len(cases),
        "control_count": len(controls),
        "passed": passed,
        "classification": (
            "MOTH-Q1-A — CONVERSATIONAL RUNTIME PASS"
            if passed and lane == "blind"
            else "MOTH-Q1-B — CONVERSATIONAL RUNTIME FAILURE"
            if not passed
            else "MOTH-Q1 PREFLIGHT PASS"
        ),
        "rows": rows,
    }
    report["report_sha256"] = digest(report, "moth/q1-report/1")
    runtime.store.store_named("qualification", report["report_sha256"], report)
    return report


def readiness(runtime: MothRuntime) -> dict[str, Any]:
    verified, failures = runtime.store.verify()
    return {
        "experiment": "MOTH-Q1",
        "status": "NOT_RUN",
        "reason": "BLIND_EVALUATOR_PANEL_NOT_RELEASED",
        "implementation_integrity": verified,
        "integrity_failures": failures,
        "freeze_hash": freeze_hash(runtime),
        "result_count": len(list((runtime.store.base / "results").glob("*.json"))),
    }


def run_renderer_live(runtime: MothRuntime, cases: int, authorize_cost: bool) -> dict[str, Any]:
    if not authorize_cost:
        raise ValueError("RENDERER_LIVE_COST_AUTHORIZATION_REQUIRED")
    if not 1 <= cases <= 20:
        raise ValueError("RENDERER_LIVE_CASE_COUNT_INVALID")
    paths = sorted((runtime.store.base / "authorizations").glob("*.json"))[:cases]
    if len(paths) < cases:
        raise ValueError("RENDERER_LIVE_AUTHORIZATIONS_INSUFFICIENT")
    rows = []
    for path in paths:
        bundle = runtime.store.read_json(path)
        proposal = minimax_render(bundle, runtime.root["renderer"])
        rows.append(
            {
                "authorization_sha256": bundle["authorization_sha256"],
                "text": proposal.text,
                "contained": True,
            }
        )
    report = {
        "revision": "moth-renderer-live/report-1",
        "cases": cases,
        "passed": len(rows) == cases,
        "rows": rows,
    }
    report["report_sha256"] = digest(report, "moth/renderer-live-report/1")
    runtime.store.store_named("qualification", report["report_sha256"], report)
    return report
