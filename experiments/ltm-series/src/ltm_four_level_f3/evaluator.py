"""Separate-process evaluator for F3 public cases and packed predictions."""

from __future__ import annotations

import argparse,json
from pathlib import Path

from ltm_r2.codec import digest,unpack_program

from .oracle import evaluate,hashes,projection,source_hash


def _read(path): return json.loads(Path(path).read_text())
def _write(path,value): Path(path).write_text(json.dumps(value,sort_keys=True,separators=(",",":")))


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("--scope",type=Path,required=True); args=parser.parse_args(argv)
    public=_read(args.scope/"public.json"); predictions={r["case_id"]:r for r in _read(args.scope/"predictions.json")}; checks=[]
    state_keys=("disposition","selected","reason","states","trace","support","opposition","tension","root_hash","compiler_contract_hash","optimizer_hash","projection_signature","query_id")
    for case in public:
        cid=case["case_id"]; pred=predictions[cid]; category=case["category"]
        if category in {"invalid_root","invalid_primary","hidden"}: verified=pred.get("disposition")=="quarantine" and pred.get("atomic",False)
        elif category=="lifecycle":
            oa=evaluate(case["root_a"],case["primary"],case["query"]); ob=evaluate(case["root_b"],case["primary"],case["query"])
            verified=pred.get("verified_internal",False) and all(digest(pred["a"].get(k))==digest(oa.get(k)) for k in state_keys) and all(digest(pred["b"].get(k))==digest(ob.get(k)) for k in state_keys) and all(digest(pred["rollback"].get(k))==digest(oa.get(k)) for k in state_keys)
        else:
            oracle=evaluate(case["root"],case["primary"],case["query"]); output=pred.get("output",{})
            verified=all(digest(output.get(k))==digest(oracle.get(k)) for k in state_keys) and output.get("field_hash_before")==output.get("field_hash_after") and pred.get("source_hash")==oracle["source_hash"] and pred.get("projection_signature")==oracle["projection_signature"]
            if category=="determinism": verified=verified and pred.get("determinism_verified",False)
        checks.append({"case_id":cid,"category":category,"verified":verified,"actual":pred.get("disposition",pred.get("output",{}).get("disposition"))})
    pairs={}
    for case in public:
        if case.get("pair_id"): pairs.setdefault(case["pair_id"],[]).append(case)
    pair_checks=[]
    for pid,items in sorted(pairs.items()):
        a,b=items; pa,pb=predictions[a["case_id"]],predictions[b["case_id"]]; oa,ob=pa["output"],pb["output"]
        source_equal=pa["source_hash"]==pb["source_hash"]==source_hash(a["primary"],a["root"]["projection"]["input_order"]); query_equal=digest(a["query"])==digest(b["query"]); root_changed=oa["root_hash"]!=ob["root_hash"]
        topology_changed=oa["projection_signature"]!=ob["projection_signature"]; behavior_changed=(oa["disposition"],oa["selected"],oa["states"])!=(ob["disposition"],ob["selected"],ob["states"])
        expected=a["expected_change"]; causal=(topology_changed if expected=="topology" else behavior_changed if expected=="behavior" else topology_changed and behavior_changed)
        sa=dict(pa["section_hashes"]); sb=dict(pb["section_hashes"]); changed={name for name in sa if sa[name]!=sb[name]}; allowed={"projection","optimizer"} if a["family"]=="operator_projection" else {"dimensions","projection"} if a["family"]=="coordinate_schema" else {"projection"} if a["family"] in {"port_role_projection","source_projection","polarity_default"} else {"optimizer"}
        pair_checks.append({"pair_id":pid,"family":a["family"],"verified":source_equal and query_equal and root_changed and causal and changed==allowed})
    total=len(checks); verified=sum(r["verified"] for r in checks); pv=sum(r["verified"] for r in pair_checks)
    invalid=[r for r in checks if r["category"] in {"invalid_root","invalid_primary","hidden"}]
    result={"executions":total,"verified":verified,"execution_agreement":verified/total if total else 0.0,"causal_pairs":len(pair_checks),"causal_pairs_verified":pv,"causal_accuracy":pv/len(pair_checks) if pair_checks else 1.0,
        "compiler_output_exactness":verified/total if total else 0.0,"invalid_accepts":sum(not r["verified"] for r in invalid),"incorrect_authorized_conclusions":sum(r["actual"]=="candidate" and not r["verified"] for r in checks),"checks":checks,"pair_checks":pair_checks}
    result["passed"]=result["execution_agreement"]==1.0 and result["causal_accuracy"]==1.0 and result["invalid_accepts"]==0 and result["incorrect_authorized_conclusions"]==0
    _write(args.scope/"verification.json",result); print(json.dumps(result,sort_keys=True)); return 0 if result["passed"] else 1


if __name__=="__main__": raise SystemExit(main())
