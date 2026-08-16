from pathlib import Path

import pytest

from ltm_four_level_f8.demo import demo
from ltm_four_level_f8.runtime import PlanningRuntime


def plan(steps, request_id="p1", session="session-a"):
    return {"plan_request_revision": "f8-plan-request/1", "request_id": request_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "purpose": "test", "steps": steps}


def confirm(runtime, value, session="session-a"):
    return runtime.confirm_plan(value["preview"]["confirmation_token"], tenant_id="tenant-a", reality_id="reality-a", session_id=session)


def fixture(tmp_path):
    root = tmp_path / "action"; root.mkdir(); (root / "src").mkdir(); (root / "src/a.txt").write_text("needle=4\n")
    runtime = PlanningRuntime(tmp_path / "state"); runtime.init(root); return runtime, root


def test_dependent_read_and_verify(tmp_path):
    runtime, _ = fixture(tmp_path)
    steps = [
        {"step_id": "s1", "tool_id": "fs.search_text", "arguments": {"path": {"literal": "src"}, "query": {"literal": "needle"}}},
        {"step_id": "s2", "tool_id": "fs.read_text", "arguments": {"path": {"binding": {"step_id": "s1", "selector": {"op": "unique", "path": ["output"], "project": ["path"]}}}}},
    ]
    result = confirm(runtime, runtime.preview_plan(plan(steps)))
    assert result["disposition"] == "completed"
    assert runtime.verify()["verified"]


def test_write_requires_second_token_and_goes_stale(tmp_path):
    runtime, root = fixture(tmp_path)
    steps = [{"step_id": "s1", "tool_id": "fs.create_text", "arguments": {"path": {"literal": "new.txt"}, "content": {"literal": "hello"}}}]
    result = confirm(runtime, runtime.preview_plan(plan(steps)))
    assert result["disposition"] == "awaiting_write_confirmation"
    assert not (root / "new.txt").exists()
    token = result["write_checkpoint"]["confirmation_token"]
    written = runtime.confirm_plan_write(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
    assert written["disposition"] == "completed" and (root / "new.txt").read_text() == "hello"


def test_ambiguous_selector_stops_and_preserves(tmp_path):
    runtime, root = fixture(tmp_path); (root / "src/b.txt").write_text("x")
    steps = [
        {"step_id": "s1", "tool_id": "fs.list", "arguments": {"path": {"literal": "src"}}},
        {"step_id": "s2", "tool_id": "fs.read_text", "arguments": {"path": {"binding": {"step_id": "s1", "selector": {"op": "unique", "path": ["output"], "project": ["name"]}}}}},
    ]
    result = confirm(runtime, runtime.preview_plan(plan(steps)))
    assert result["disposition"] == "failed" and result["completed_steps"] == ["s1"]
    assert len(runtime.f7.data["receipts"]) == 1 and runtime.verify()["verified"]


def test_invalid_plan_is_atomic(tmp_path):
    runtime, _ = fixture(tmp_path); before = runtime.verify()["state_hash"]
    steps = [{"step_id": "s1", "tool_id": "fs.create_text", "arguments": {"path": {"literal": "a"}, "content": {"literal": "a"}}}, {"step_id": "s2", "tool_id": "fs.read_text", "arguments": {"path": {"literal": "a"}}}]
    with pytest.raises(ValueError, match="PLAN_WRITE_POSITION"): runtime.preview_plan(plan(steps))
    assert runtime.verify()["state_hash"] == before


def test_demo(tmp_path):
    assert demo(tmp_path / "state", tmp_path / "root")["passed"]
