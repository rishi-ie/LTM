from pathlib import Path
from ltm_four_level_f9.runtime import IntegratedRuntime

def test_f9_boots_full_safe_disagreement_stack(tmp_path):
    root=tmp_path/"action"; root.mkdir(); runtime=IntegratedRuntime(tmp_path/"state"); runtime.init(root,verify_weights=False)
    assert runtime.verify()["verified"]
    assert runtime.f8.f7.f6.data["revision"]=="natural-conversation-f61/1"

def test_f9_action_receipt_changes_whole_stack_lineage(tmp_path):
    root=tmp_path/"action"; root.mkdir(); runtime=IntegratedRuntime(tmp_path/"state"); runtime.init(root,verify_weights=False); before=runtime.data["active_generation"]
    preview=runtime.preview_action({"action_request_revision":"f7-action-request/1","request_id":"action","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","tool_id":"calc.decimal","arguments":{"expression":"1+1"}})
    runtime.confirm_action(preview["preview"]["confirmation_token"],tenant_id="tenant-a",reality_id="reality-a",session_id="session-a")
    assert before != runtime.data["active_generation"] and runtime.verify()["verified"]

def test_f9_controlled_turn_publishes_whole_stack_lineage(tmp_path):
    root=tmp_path/"action"; root.mkdir(); runtime=IntegratedRuntime(tmp_path/"state"); runtime.init(root,verify_weights=False); before=runtime.data["active_generation"]
    result=runtime.controlled_turn({"turn_revision":"controlled-conversation/1","turn_id":"memory","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","text":"Assume for this session: positive \"context\"."})
    assert result["disposition"]=="committed" and before != runtime.data["active_generation"] and runtime.verify()["verified"]
