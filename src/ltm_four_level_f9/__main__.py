import argparse,json
from pathlib import Path
from .demo import demo
from .runtime import IntegratedRuntime
from .templates import root_template,primary_source
def _read(path): return json.loads(Path(path).read_text())
def main():
    p=argparse.ArgumentParser(prog="parasite_f9"); p.add_argument("command",choices=("init","turn","controlled","clear-session","preview-action","confirm-action","preview-plan","confirm-plan","confirm-plan-write","inspect","explain","activate-generation","verify","demo","run-all")); p.add_argument("--workspace",type=Path,default=Path("workspaces/parasite-f9")); p.add_argument("--action-root",type=Path); p.add_argument("--input",type=Path); p.add_argument("--token"); p.add_argument("--session",default="session-a"); p.add_argument("--kind"); p.add_argument("--id"); p.add_argument("--generation"); a=p.parse_args();
    if a.command=="run-all":
        from .runner import run_all; result=run_all(a.workspace)
    elif a.command=="demo": result=demo(a.workspace,a.action_root)
    else:
        r=IntegratedRuntime(a.workspace)
        if a.command=="init": result=r.init(a.action_root,verify_weights=True)
        elif a.command=="turn": result=r.turn(_read(a.input))
        elif a.command=="controlled": result=r.controlled_turn(_read(a.input))
        elif a.command=="clear-session": result=r.clear_session(a.session)
        elif a.command=="preview-action": result=r.preview_action(_read(a.input))
        elif a.command=="confirm-action": result=r.confirm_action(a.token,tenant_id="tenant-a",reality_id="reality-a",session_id=a.session)
        elif a.command=="preview-plan": result=r.preview_plan(_read(a.input))
        elif a.command=="confirm-plan": result=r.confirm_plan(a.token,tenant_id="tenant-a",reality_id="reality-a",session_id=a.session)
        elif a.command=="confirm-plan-write": result=r.confirm_plan_write(a.token,tenant_id="tenant-a",reality_id="reality-a",session_id=a.session)
        elif a.command=="inspect": result=r.inspect(a.session)
        elif a.command=="explain": result=r.explain(a.kind,a.id)
        elif a.command=="activate-generation": r.activate_generation(a.generation); result=r.inspect(a.session)
        else: result=r.verify()
    print(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2)); return 0 if result.get("passed",result.get("verified",True)) else 1
if __name__=="__main__": raise SystemExit(main())
