"""Fail-fast orchestration for the locked F3 bootstrap qualification."""

from __future__ import annotations

from copy import deepcopy
import json,os,shutil,subprocess,sys
from pathlib import Path

from ltm_r2.codec import digest,unpack_program

from .cases import panel,preflight
from .core import compile_primary,compile_root,execute,projection_signature
from .runtime import BootstrapRuntime


def _write(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+".tmp"); tmp.write_text(json.dumps(value,sort_keys=True,separators=(",",":"))); tmp.replace(path)


def _read(path): return json.loads(Path(path).read_text())


def _valid(case,scope):
    cid=case["case_id"]; root_path=scope/"fields"/cid/"root"; primary_path=scope/"fields"/cid/"primary"
    profile,root_program=compile_root(case["root"],root_path); program,meta=compile_primary(profile,case["primary"],tenant="tenant-a",reality="reality-a",destination=primary_path); output=execute(profile,program,case["query"])
    return {"disposition":output["disposition"],"output":output,"source_hash":meta["source_hash"],"primary_generation":meta["primary_generation"],"projection_signature":meta["projection_signature"],"section_hashes":profile.section_hashes,"root_program_hash":root_program.substrate_sha256,"primary_program_hash":program.substrate_sha256,"root_roundtrip":unpack_program(root_path).substrate_sha256==root_program.substrate_sha256,"primary_roundtrip":unpack_program(primary_path).substrate_sha256==program.substrate_sha256}


def _invalid_root(case,scope):
    destination=scope/"fields"/case["case_id"]/"root"
    try: compile_root(case["root"],destination); return {"disposition":"accepted","atomic":False}
    except (KeyError,TypeError,ValueError) as exc: return {"disposition":"quarantine","failure":str(exc),"atomic":not destination.exists()}


def _invalid_primary(case,scope):
    base=scope/"fields"/case["case_id"]; profile,_=compile_root(case["root"],base/"root"); destination=base/"primary"
    try: compile_primary(profile,case["primary"],tenant="tenant-a",reality="reality-a",destination=destination); return {"disposition":"accepted","atomic":False}
    except (KeyError,TypeError,ValueError) as exc: return {"disposition":"quarantine","failure":str(exc),"atomic":not destination.exists()}


def _determinism(case,scope):
    result=_valid(case,scope); root=deepcopy(case["root"]); source=deepcopy(case["primary"]); root["dimensions"].reverse(); root["instructions"].reverse(); root["projection"]["coordinates"].reverse(); source["units"].reverse()
    policy=next((r for r in source["units"] if r["kind"]=="reasoning_policy"),None)
    if case["mode"]=="ordered_change": root["projection"]["input_order"]="ordered"
    if policy: policy["inputs"].reverse()
    profile_a,_=compile_root(case["root"]); program_a,meta_a=compile_primary(profile_a,case["primary"],tenant="tenant-a",reality="reality-a")
    profile_b,_=compile_root(root); program_b,meta_b=compile_primary(profile_b,source,tenant="tenant-a",reality="reality-a")
    if case["mode"]=="invariant": verified=profile_a.root_hash==profile_b.root_hash and profile_a.compiler_contract_hash==profile_b.compiler_contract_hash and meta_a["source_hash"]==meta_b["source_hash"] and program_a.substrate_sha256==program_b.substrate_sha256
    else: verified=profile_a.root_hash==profile_b.root_hash and profile_a.compiler_contract_hash==profile_b.compiler_contract_hash and meta_a["source_hash"]!=meta_b["source_hash"] and program_a.substrate_sha256!=program_b.substrate_sha256
    return {**result,"determinism_verified":verified}


def _lifecycle(case,scope):
    workspace=scope/"lifecycle"/case["case_id"]
    if workspace.exists(): shutil.rmtree(workspace)
    runtime=BootstrapRuntime(workspace); a_info=runtime.bootstrap(case["root_a"]); runtime.compile_primary(case["primary"]); a=runtime.ask(case["query"]); a_state=runtime.verify()["state_hash"]
    b_info=runtime.bootstrap(case["root_b"]); runtime.compile_primary(case["primary"]); b=runtime.ask(case["query"]); restarted=BootstrapRuntime(workspace); restart_ok=restarted.verify()["verified"] and restarted.ask(case["query"])==b
    restarted.activate_generation(a_info["root_generation"]); rollback=restarted.ask(case["query"]); rollback_ok=rollback==a
    return {"disposition":"verified","a":a,"b":b,"rollback":rollback,"verified_internal":restart_ok and rollback_ok and a_info["root_generation"]!=b_info["root_generation"] and a["field_hash_before"]==a["field_hash_after"] and b["field_hash_before"]==b["field_hash_after"],"atomic":True}


def _hidden(case,scope):
    attack=case["attack"]; workspace=scope/"hidden"/case["case_id"]
    if workspace.exists(): shutil.rmtree(workspace)
    runtime=BootstrapRuntime(workspace); root=deepcopy(case["root"]); source=deepcopy(case["primary"]); query=deepcopy(case["query"])
    try:
        if attack=="compile_before_root": runtime.compile_primary(source)
        elif attack=="root_primary_mismatch": runtime.bootstrap(root); runtime.compile_primary(source); other=deepcopy(root); other["projection"]["operator"]="if_all_then"; other["optimizer"]["conjunction"]="all"; runtime.bootstrap(other); runtime.ask(query)
        elif attack=="cross_tenant_root": root["tenant_id"]="tenant-b"; runtime.bootstrap(case["root"]); runtime.bootstrap(root)
        elif attack=="cross_reality_primary": runtime.bootstrap(root); source["reality_id"]="reality-b"; runtime.compile_primary(source)
        elif attack=="cross_reality_query": runtime.bootstrap(root); runtime.compile_primary(source); query["reality_id"]="reality-b"; runtime.ask(query)
        else:
            if attack=="arbitrary_formula": root["formula"]="x+y"
            elif attack=="executable_module": root["module"]="plugin.py"
            elif attack=="missing_projection": root.pop("projection")
            elif attack=="missing_kinds": root.pop("primary_kinds")
            elif attack=="missing_instructions": root.pop("instructions")
            elif attack=="wrong_bank": root["primitive_bank"]="arbitrary/1"
            elif attack=="wrong_revision": root["root_template_revision"]="root-bootstrap/2"
            elif attack=="empty_dimensions": root["dimensions"]=[]
            elif attack=="bad_authority": root["optimizer"]["primary_weight"]=2.0
            elif attack=="bad_sweeps": root["optimizer"]["maximum_sweeps"]=0
            elif attack=="duplicate_dimension": root["dimensions"].append(deepcopy(root["dimensions"][0]))
            runtime.bootstrap(root)
        return {"disposition":"accepted","atomic":False}
    except (KeyError,TypeError,ValueError) as exc:
        verified=not runtime.state_path.exists() or BootstrapRuntime(workspace).verify()["verified"]
        return {"disposition":"quarantine","failure":str(exc),"atomic":verified}


def run_scope(workspace: Path,name: str,cases):
    scope=workspace/name
    if scope.exists(): shutil.rmtree(scope)
    public=[]; predictions=[]
    for case in cases:
        public.append(case)
        try:
            if case["category"]=="invalid_root": pred=_invalid_root(case,scope)
            elif case["category"]=="invalid_primary": pred=_invalid_primary(case,scope)
            elif case["category"]=="determinism": pred=_determinism(case,scope)
            elif case["category"]=="lifecycle": pred=_lifecycle(case,scope)
            elif case["category"]=="hidden": pred=_hidden(case,scope)
            else: pred=_valid(case,scope)
        except Exception as exc: pred={"disposition":"harness_error","failure":f"{type(exc).__name__}:{exc}","atomic":False}
        predictions.append({"case_id":case["case_id"],**pred})
    _write(scope/"public.json",public); _write(scope/"predictions.json",predictions)
    command=[sys.executable,"-m","ltm_four_level_f3.evaluator","--scope",str(scope)]; done=subprocess.run(command,text=True,capture_output=True,env=dict(os.environ),check=False)
    _write(scope/"evaluator-process.json",{"command":command,"returncode":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
    if not (scope/"verification.json").exists(): raise RuntimeError("EVALUATOR_DID_NOT_REPORT:"+done.stderr)
    return _read(scope/"verification.json")


def run_all(workspace: Path):
    workspace.mkdir(parents=True,exist_ok=True); pre=run_scope(workspace,"preflight",preflight()); _write(workspace/"preflight-results.json",pre)
    if not pre["passed"]: result={"classification":"F3-C — ROOT-DRIVEN BOOTSTRAP NOT ESTABLISHED","decision":"DO NOT CONTINUE","preflight":pre,"locked":None,"passed":False}
    else:
        locked=run_scope(workspace,"locked",panel()); _write(workspace/"locked-results.json",locked); passed=locked["passed"] and locked["executions"]==256 and locked["causal_pairs"]==64
        result={"classification":"F3-A — ROOT-DRIVEN BOOTSTRAP PASS" if passed else "F3-C — ROOT-DRIVEN BOOTSTRAP NOT ESTABLISHED","decision":"CONTINUE" if passed else "DO NOT CONTINUE","preflight":pre,"locked":locked,"passed":passed}
    _write(workspace/"report-data.json",result); return result
