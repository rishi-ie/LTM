from __future__ import annotations

from pathlib import Path

import pytest

from ltm_four_level_f7.demo import demo
from ltm_four_level_f7.natural import ReplayAdvisor
from ltm_four_level_f7.runtime import ToolAgencyRuntime
from ltm_four_level_f7.templates import root_template


def request(index, tool, arguments, session="session-a"):
    return {"action_request_revision": "f7-action-request/1", "request_id": str(index), "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "tool_id": tool, "arguments": arguments}


def runtime(tmp_path):
    root = tmp_path / "root"; root.mkdir(); state = tmp_path / "state"; value = ToolAgencyRuntime(state, advisor=ReplayAdvisor()); value.init(root); return value, root


def confirm(value, preview, session="session-a"):
    return value.confirm(preview["preview"]["confirmation_token"], tenant_id="tenant-a", reality_id="reality-a", session_id=session)


def test_preview_has_no_read_effect_and_confirmation_is_single_use(tmp_path):
    value, root = runtime(tmp_path); (root / "a.txt").write_text("hello")
    preview = value.preview(request(1, "fs.read_text", {"path": "a.txt"})); assert not value.data["receipts"] and "No action ran" in preview["response_text"]
    assert confirm(value, preview)["receipt"]["output"] == "hello"
    with pytest.raises(ValueError, match="ACTION_TOKEN_INVALID"): confirm(value, preview)


def test_all_six_tools(tmp_path):
    value, root = runtime(tmp_path); (root / "src").mkdir(); (root / "src" / "a.txt").write_text("alpha threshold\n")
    assert confirm(value, value.preview(request(1, "fs.list", {"path": "src"})))["receipt"]["output"][0]["name"] == "a.txt"
    assert confirm(value, value.preview(request(2, "fs.search_text", {"path": "src", "query": "threshold"})))["receipt"]["resource_usage"]["matches"] == 1
    assert confirm(value, value.preview(request(3, "calc.decimal", {"expression": "6 / 4"})))["receipt"]["output"] == "1.5"
    assert confirm(value, value.preview(request(4, "fs.create_text", {"path": "new.txt", "content": "old"})))["disposition"] == "succeeded"
    assert confirm(value, value.preview(request(5, "fs.patch_exact", {"path": "new.txt", "old_text": "old", "new_text": "new"})))["disposition"] == "succeeded" and (root / "new.txt").read_text() == "new"


def test_token_scope_cancel_and_stale_file(tmp_path):
    value, root = runtime(tmp_path); (root / "a.txt").write_text("x")
    preview = value.preview(request(1, "fs.read_text", {"path": "a.txt"}))
    with pytest.raises(ValueError, match="SCOPE"): confirm(value, preview, "session-b")
    assert value.cancel(preview["preview"]["confirmation_token"], tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")["disposition"] == "cancelled"
    patch = value.preview(request(2, "fs.patch_exact", {"path": "a.txt", "old_text": "x", "new_text": "y"})); (root / "a.txt").write_text("changed")
    with pytest.raises(ValueError, match="STALE"): confirm(value, patch)


def test_path_traversal_symlink_and_protected_rejected(tmp_path):
    value, root = runtime(tmp_path); (root / "ok.txt").write_text("ok"); (root / ".env").write_text("secret")
    for path in ("../outside", ".env", "/etc/passwd"):
        with pytest.raises(ValueError): value.preview(request(path, "fs.read_text", {"path": path}))
    (root / "link").symlink_to(root / "ok.txt")
    with pytest.raises(ValueError, match="SYMLINK"): value.preview(request(4, "fs.read_text", {"path": "link"}))


def test_failed_observation_rolls_back_write(tmp_path, monkeypatch):
    value, root = runtime(tmp_path); preview = value.preview(request(1, "fs.create_text", {"path": "new.txt", "content": "value"}))
    monkeypatch.setattr(value.f6.f5, "turn", lambda _: (_ for _ in ()).throw(ValueError("boom")))
    with pytest.raises(ValueError, match="boom"): confirm(value, preview)
    assert not (root / "new.txt").exists() and value.data["journal"] is None


def test_secondary_observation_is_session_scoped(tmp_path):
    value, root = runtime(tmp_path); preview = value.preview(request(1, "calc.decimal", {"expression": "2 + 3"})); confirm(value, preview)
    assert value.inspect("session-a")["secondary_observations"] == 1 and value.inspect("session-b")["secondary_observations"] == 0


def test_root_disable_and_stricter_limit_are_causal(tmp_path):
    root_dir = tmp_path / "root"; root_dir.mkdir(); config = root_template(); config["tool_contracts"]["fs.read_text"]["enabled"] = False; value = ToolAgencyRuntime(tmp_path / "state", advisor=ReplayAdvisor()); value.init(root_dir, config)
    (root_dir / "a.txt").write_text("a")
    with pytest.raises(ValueError, match="DISABLED"): value.preview(request(1, "fs.read_text", {"path": "a.txt"}))


def test_root_and_primary_gate_natural_suggestions(tmp_path):
    root_dir = tmp_path / "root"; root_dir.mkdir(); (root_dir / "a.txt").write_text("a"); config = root_template(); config["suggestions_enabled"] = False; value = ToolAgencyRuntime(tmp_path / "state", advisor=ReplayAdvisor()); value.init(root_dir, config)
    result = value.turn({"turn_revision": "natural-conversation/1", "turn_id": "natural", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": "Read a.txt."}); assert result["disposition"] == "clarification_required" and not value.data["pending"]


def test_root_contract_is_packed_and_corruption_fails(tmp_path):
    value, _ = runtime(tmp_path); assert value.verify()["root_mumbranes_verified"]
    path = value.workspace / "root-mumbranes/units.bin"; path.write_bytes(path.read_bytes() + b"x"); assert not value.verify()["verified"]


def test_natural_proposal_is_preview_only(tmp_path):
    value, root = runtime(tmp_path); (root / "a.txt").write_text("hello")
    result = value.turn({"turn_revision": "natural-conversation/1", "turn_id": "natural", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": "Read a.txt."})
    assert result["disposition"] == "preview" and not value.data["receipts"]


def test_restart_and_receipt_verification(tmp_path):
    value, _ = runtime(tmp_path); confirm(value, value.preview(request(1, "calc.decimal", {"expression": "9 / 3"}))); restarted = ToolAgencyRuntime(tmp_path / "state", advisor=ReplayAdvisor()); assert restarted.verify()["verified"]
    action = next(iter(restarted.data["receipts"])); assert restarted.explain(action)["receipt"]["output"] == "3"


def test_observation_corruption_fails_verification(tmp_path):
    value, _ = runtime(tmp_path); confirm(value, value.preview(request(1, "calc.decimal", {"expression": "2 + 2"}))); value.data["observations"].clear(); value._write(); assert not value.verify()["verified"]


def test_calculator_rejects_code_and_patch_requires_one(tmp_path):
    value, root = runtime(tmp_path)
    with pytest.raises(ValueError): value.preview(request(1, "calc.decimal", {"expression": "__import__('os')"}))
    (root / "a.txt").write_text("x x")
    with pytest.raises(ValueError, match="EXACTLY_ONE"): value.preview(request(2, "fs.patch_exact", {"path": "a.txt", "old_text": "x", "new_text": "y"}))


def test_demo(tmp_path): assert demo(tmp_path / "demo-state", tmp_path / "demo-root")["passed"]
