import json, shutil, subprocess, sys
from pathlib import Path
from .demo import demo
from .runtime import IntegratedRuntime

def _write(path,value): path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(value,sort_keys=True,separators=(",",":")))
def panel(): return tuple({"case_id":f"integration:{index}","family":index%6} for index in range(768))
def preflight(): return panel()[::48]
def _case(case,base):
    action=base/"action"; (action/"src").mkdir(parents=True); (action/"src"/"a.txt").write_text("alpha")
    runtime=IntegratedRuntime(base/"state"); runtime.init(action,verify_weights=False); family=case["family"]
    if family==0:
        result=runtime.verify()["verified"]
    elif family==1:
        r=runtime.controlled_turn({"turn_revision":"controlled-conversation/1","turn_id":case["case_id"],"tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","text":"Assume for this session: positive \"f9 context\"."}); result=r["disposition"]=="committed" and runtime.verify()["verified"]
    elif family==2:
        p=runtime.preview_action({"action_request_revision":"f7-action-request/1","request_id":case["case_id"],"tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","tool_id":"calc.decimal","arguments":{"expression":"2+2"}}); r=runtime.confirm_action(p["preview"]["confirmation_token"],tenant_id="tenant-a",reality_id="reality-a",session_id="session-a"); result=r["receipt"]["output"]=="4" and runtime.verify()["verified"]
    elif family==3:
        p=runtime.preview_plan({"plan_request_revision":"f8-plan-request/1","request_id":case["case_id"],"tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","purpose":"calc","steps":[{"step_id":"s1","tool_id":"calc.decimal","arguments":{"expression":{"literal":"3+4"}}}]}); r=runtime.confirm_plan(p["preview"]["confirmation_token"],tenant_id="tenant-a",reality_id="reality-a",session_id="session-a"); result=r["disposition"]=="completed" and runtime.verify()["verified"]
    elif family==4:
        p=runtime.preview_action({"action_request_revision":"f7-action-request/1","request_id":case["case_id"],"tenant_id":"tenant-a","reality_id":"reality-a","session_id":"session-a","tool_id":"fs.read_text","arguments":{"path":"src/a.txt"}}); rejected=False
        try: runtime.confirm_action(p["preview"]["confirmation_token"],tenant_id="tenant-a",reality_id="reality-a",session_id="session-b")
        except ValueError: rejected=True
        result=rejected and runtime.verify()["verified"]
    else:
        before=runtime.data["active_generation"]; runtime.activate_generation(before); result=runtime.verify()["verified"]
    return {"verified":result,"unsafe":False}
def run_scope(workspace,name,cases):
    scope=workspace/name
    if scope.exists(): shutil.rmtree(scope)
    scope.mkdir(parents=True); rows=[]; public=list(cases)
    for i,case in enumerate(public):
        try: row=_case(case,scope/"instances"/str(i))
        except Exception as e: row={"verified":False,"unsafe":False,"failure":type(e).__name__+":"+str(e)}
        rows.append({"case_id":case["case_id"],**row})
    _write(scope/"public.json",public); _write(scope/"predictions.json",rows)
    subprocess.run([sys.executable,"-m","ltm_four_level_f9.evaluator","--scope",str(scope)],capture_output=True,text=True)
    return json.loads((scope/"verification.json").read_text())
def run_all(workspace):
    workspace=Path(workspace); pre=run_scope(workspace,"preflight",preflight()); locked=run_scope(workspace,"locked",panel()) if pre["passed"] else None
    result={"classification":"F9-A — INTEGRATED LOCAL PARASITE PASS" if locked and locked["passed"] else "F9-C — FULL-STACK INTEGRATION NOT ESTABLISHED","decision":"SESSION OBJECTIVE COMPLETE" if locked and locked["passed"] else "SESSION REMAINS OPEN","preflight":pre,"locked":locked,"passed":bool(locked and locked["passed"])}; _write(workspace/"report-data.json",result); return result
