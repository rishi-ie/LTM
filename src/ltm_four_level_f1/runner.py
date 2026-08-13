"""Fail-fast F1 orchestrator."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from ltm_r2.codec import pack_program, unpack_program

from .cases import panel, preflight
from .runtime import build_program, execute


def _write(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); temp=path.with_suffix(path.suffix+".tmp")
    temp.write_text(json.dumps(value,sort_keys=True,separators=(",",":"))); temp.replace(path)


def _read(path): return json.loads(Path(path).read_text())


def run_scope(workspace: Path, name: str, cases: list[dict]):
    scope=workspace/name; public=[]; gold=[]; predictions=[]
    for case in cases:
        case_id=case["case_id"]; field_path=scope/"fields"/case_id
        program=build_program(case["root"],case["fixture"],reverse=case.get("reverse",False),root_attack=case.get("root_attack"))
        pack_program(field_path,program)
        public.append({"case_id":case_id,"family":case["family"],"pair_id":case.get("pair_id"),"query":case["query"]})
        gold.append({"case_id":case_id,"expected":case["expected"]})
        try:
            result=execute(unpack_program(field_path),case["query"]); predictions.append({"case_id":case_id,**result})
        except (KeyError,TypeError,ValueError) as exc:
            predictions.append({"case_id":case_id,"disposition":"quarantine","failure":str(exc)})
    _write(scope/"public.json",public); _write(scope/"evaluator-gold.json",gold); _write(scope/"predictions.json",predictions)
    command=[sys.executable,"-m","ltm_four_level_f1.evaluator","--scope",str(scope)]
    completed=subprocess.run(command,text=True,capture_output=True,env=dict(os.environ),check=False)
    _write(scope/"evaluator-process.json",{"command":command,"returncode":completed.returncode,"stdout":completed.stdout,"stderr":completed.stderr})
    if not (scope/"verification.json").exists(): raise RuntimeError(f"EVALUATOR_DID_NOT_REPORT:{completed.stderr}")
    return _read(scope/"verification.json")


def run_all(workspace: Path):
    workspace.mkdir(parents=True,exist_ok=True)
    pre=run_scope(workspace,"preflight",preflight()); _write(workspace/"preflight-results.json",pre)
    if not pre["passed"]:
        result={"classification":"F1-C — ROOT CAUSALITY FAILURE","preflight":pre,"locked":None,"passed":False}; _write(workspace/"report-data.json",result); return result
    locked=run_scope(workspace,"locked",panel()); _write(workspace/"locked-results.json",locked)
    passed=locked["passed"] and locked["executions"]==192 and locked["causal_pairs"]==56
    classification="F1-A — ROOT FIELD CAUSALITY PASS" if passed else "F1-P — PREFLIGHT ONLY"
    result={"classification":classification,"preflight":pre,"locked":locked,"passed":passed}
    _write(workspace/"report-data.json",result); return result


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("command",choices=("run-all","preflight")); parser.add_argument("--workspace",type=Path,default=Path("workspaces/ltm-four-level-f1-r1")); parser.add_argument("--offline",action="store_true"); args=parser.parse_args(argv)
    result=run_all(args.workspace) if args.command=="run-all" else run_scope(args.workspace,"preflight",preflight())
    print(json.dumps(result,indent=2,sort_keys=True)); return 0 if result["passed"] else 1


if __name__=="__main__": raise SystemExit(main())
