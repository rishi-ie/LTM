from pathlib import Path
import shutil
from .runtime import IntegratedRuntime

def _context(): return {"tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a"}
def demo(workspace: Path, action_root: Path):
    if workspace.exists(): shutil.rmtree(workspace)
    if action_root.exists(): shutil.rmtree(action_root)
    (action_root / "src").mkdir(parents=True); (action_root / "src" / "facts.txt").write_text("gate=open\n")
    runtime=IntegratedRuntime(workspace); runtime.init(action_root)
    session=runtime.controlled_turn({"turn_revision":"controlled-conversation/1","turn_id":"f9-session","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","text":"Assume for this session: positive \"the northern gate is open\"."})
    durable=runtime.controlled_turn({"turn_revision":"controlled-conversation/1","turn_id":"f9-weight","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","text":"Propose for this reality: positive \"the archive is sealed\"."})
    confirmed=runtime.controlled_turn({"turn_revision":"controlled-conversation/1","turn_id":"f9-confirm","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","text":"confirm " + durable["confirmation_token"]})
    action={"action_request_revision":"f7-action-request/1","request_id":"f9-read","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","tool_id":"fs.read_text","arguments":{"path":"src/facts.txt"}}
    preview=runtime.preview_action(action); read=runtime.confirm_action(preview["preview"]["confirmation_token"],**_context())
    plan={"plan_request_revision":"f8-plan-request/1","request_id":"f9-plan","tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","purpose":"calculate","steps":[{"step_id":"s1","tool_id":"calc.decimal","arguments":{"expression":{"literal":"2+3"}}}]}
    plan_preview=runtime.preview_plan(plan); plan_result=runtime.confirm_plan(plan_preview["preview"]["confirmation_token"],**_context())
    restarted=IntegratedRuntime(workspace)
    passed=(session["disposition"]=="committed" and durable["disposition"]=="preview" and confirmed["disposition"]=="committed" and read["disposition"]=="succeeded" and plan_result["disposition"]=="completed" and restarted.verify()["verified"])
    return {"passed":passed,"verification":restarted.verify(),"read_output":read["receipt"]["output"],"plan_steps":plan_result["completed_steps"]}
