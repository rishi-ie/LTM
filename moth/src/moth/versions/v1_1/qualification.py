"""Deterministic integration-panel runner for Moth 1.1."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from moth.hashing import content_sha256, digest
from moth.sessions import split_live_turn

from .runtime import MothRuntimeV11


def run_panel(runtime: MothRuntimeV11, panel_path: str | Path) -> dict[str, Any]:
    panel_bytes = Path(panel_path).read_bytes()
    panel = json.loads(panel_bytes)
    rows = []
    started = time.perf_counter()
    for case in (*panel.get("cases", ()), *panel.get("controls", ())):
        session = case.get("session_id", case["case_id"])
        checkpoints: dict[int, list[dict[str, Any]]] = {}
        for checkpoint in case.get("checkpoints", ()):
            checkpoints.setdefault(int(checkpoint["after_turn"]), []).append(checkpoint)
        turns: dict[int, str] = {}
        for turn_index, turn in enumerate(case.get("turns", ())):
            turn_session = turn.get("session_id", session)
            if turn["speaker"] == "user":
                statements, question = split_live_turn(turn["text"])
                if question:
                    raise ValueError("MOTH_1_1_PANEL_INLINE_QUESTION_UNSUPPORTED")
                if statements:
                    turns[turn_index] = runtime.grq.add_user_turn(
                        turn_session, " ".join(statements), turn_index
                    )
            elif turn["speaker"] == "forget":
                runtime.store.forget_turn(turn_session, turns[int(turn["turn_index"])])
            elif turn["speaker"] != "assistant":
                raise ValueError("MOTH_1_1_PANEL_SPEAKER_INVALID")
            for checkpoint in checkpoints.get(turn_index, ()):
                result = runtime.grq.ask(
                    case_id=case["case_id"],
                    checkpoint_id=checkpoint["checkpoint_id"],
                    session_id=session,
                    question=checkpoint["question"],
                )
                replay = runtime.grq.replay(result.result_sha256)
                rows.append(
                    {
                        "case_id": case["case_id"],
                        "checkpoint_id": checkpoint["checkpoint_id"],
                        "expected": checkpoint["expected"],
                        "actual": result.disposition,
                        "passed": result.disposition == checkpoint["expected"],
                        "replay_ok": replay.result_sha256 == result.result_sha256,
                        "result_sha256": result.result_sha256,
                    }
                )
    passed = bool(rows) and all(row["passed"] and row["replay_ok"] for row in rows)
    report = {
        "revision": "moth-1.1-regression/1",
        "classification": (
            "MOTH-1.1 GRQ3 REGRESSION PASS"
            if passed
            else "MOTH-1.1 GRQ3 REGRESSION FAILURE"
        ),
        "passed": passed,
        "panel_file_sha256": content_sha256(panel_bytes),
        "case_count": len(panel.get("cases", ())),
        "control_count": len(panel.get("controls", ())),
        "checkpoint_count": len(rows),
        "accuracy": sum(row["passed"] for row in rows) / len(rows) if rows else 0.0,
        "replay_accuracy": sum(row["replay_ok"] for row in rows) / len(rows) if rows else 0.0,
        "counterexamples": [row for row in rows if not row["passed"]],
        "rows": rows,
        "runtime_seconds": time.perf_counter() - started,
    }
    report["semantic_run_sha256"] = digest(
        (
            report["panel_file_sha256"],
            tuple(
                (
                    row["case_id"],
                    row["checkpoint_id"],
                    row["expected"],
                    row["actual"],
                    row["replay_ok"],
                )
                for row in rows
            ),
        ),
        "moth-1.1/semantic-run/1",
    )
    report["report_sha256"] = digest(report, "moth-1.1/regression-report/1")
    runtime.store.store_named("moth-1.1/reports", report["report_sha256"], report)
    return report
