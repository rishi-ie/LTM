"""Fail-fast F2 qualification runner."""

from __future__ import annotations

import argparse, json, os, subprocess, sys
from pathlib import Path

from ltm_r2.codec import pack_program, unpack_program

from .cases import panel, preflight
from .runtime import build_program, execute


def _write(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,sort_keys=True,separators=(",",":"))); tmp.replace(path)


def _read(path): return json.loads(Path(path).read_text())


def run_scope(workspace: Path, name: str, cases):
    scope=workspace/name; public=[]; gold=[]; predictions=[]
    for case in cases:
        cid=case["case_id"]; path=scope/"fields"/cid
        public.append({key:case.get(key) for key in ("case_id","family","pair_id","intervention_tier","query")})
        gold.append({"case_id":cid,"expected":case["expected"]})
        try:
            program=build_program(case["fixture"],reverse=case.get("reverse",False),attack=case.get("attack")); pack_program(path,program)
            result=execute(unpack_program(path),case["query"])
            if case["family"]=="restart":
                replay=execute(unpack_program(path),case["query"]); other=execute(unpack_program(path),{**case["query"],"session":2})
                result["restart_equal"]=result==replay
                result["weight_session_equal"]=all(result[key]==other[key] for key in ("disposition","selected","states","support","opposition","tier_hashes"))
            predictions.append({"case_id":cid,**result})
        except (KeyError,TypeError,ValueError) as exc:
            predictions.append({"case_id":cid,"disposition":"quarantine","failure":str(exc)})
    _write(scope/"public.json",public); _write(scope/"evaluator-gold.json",gold); _write(scope/"predictions.json",predictions)
    command=[sys.executable,"-m","ltm_four_level_f2.evaluator","--scope",str(scope)]
    done=subprocess.run(command,text=True,capture_output=True,env=dict(os.environ),check=False)
    _write(scope/"evaluator-process.json",{"command":command,"returncode":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
    if not (scope/"verification.json").exists(): raise RuntimeError("EVALUATOR_DID_NOT_REPORT:"+done.stderr)
    return _read(scope/"verification.json")


def run_all(workspace: Path):
    workspace.mkdir(parents=True,exist_ok=True); pre=run_scope(workspace,"preflight",preflight()); _write(workspace/"preflight-results.json",pre)
    if not pre["passed"]:
        result={"classification":"F2-C — FOUR-TIER COMPOSITION NOT ESTABLISHED","decision":"DO NOT CONTINUE","preflight":pre,"locked":None,"passed":False}
    else:
        locked=run_scope(workspace,"locked",panel()); _write(workspace/"locked-results.json",locked)
        passed=locked["passed"] and locked["executions"]==320 and locked["causal_pairs"]==112
        result={"classification":"F2-A — FOUR-TIER COMPOSITION PASS" if passed else "F2-C — FOUR-TIER COMPOSITION NOT ESTABLISHED",
                "decision":"CONTINUE" if passed else "DO NOT CONTINUE","preflight":pre,"locked":locked,"passed":passed}
    _write(workspace/"report-data.json",result); return result


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("command",choices=("run-all","preflight","verify","inspect")); parser.add_argument("--workspace",type=Path,default=Path("workspaces/ltm-four-level-f2-r1")); parser.add_argument("--offline",action="store_true"); args=parser.parse_args(argv)
    if args.command=="run-all": result=run_all(args.workspace)
    elif args.command=="preflight": result=run_scope(args.workspace,"preflight",preflight())
    else: result=_read(args.workspace/"report-data.json")
    print(json.dumps(result,indent=2,sort_keys=True)); return 0 if result.get("passed") else 1


if __name__=="__main__": raise SystemExit(main())
