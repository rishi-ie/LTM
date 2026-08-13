"""Separate-process, full-state F2 evaluator."""

from __future__ import annotations

import argparse, json
from pathlib import Path

from ltm_r2.codec import digest, unpack_program

from .oracle import evaluate


def _read(path): return json.loads(Path(path).read_text())
def _write(path,value): Path(path).write_text(json.dumps(value,sort_keys=True,separators=(",",":")))


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("--scope",type=Path,required=True); args=parser.parse_args(argv)
    public=_read(args.scope/"public.json"); gold={r["case_id"]:r["expected"] for r in _read(args.scope/"evaluator-gold.json")}; predictions={r["case_id"]:r for r in _read(args.scope/"predictions.json")}; checks=[]
    full_keys=("identity","response_mode","disposition","selected","reason","states","trace","support","opposition","tension","contributors","root_hash","tier_hashes","field_hash_before","field_hash_after","substrate_hash","session","query_id","certificate_hash")
    for row in public:
        cid=row["case_id"]; pred=predictions[cid]; expected=gold[cid]
        if expected.get("disposition")=="quarantine": verified=pred.get("disposition")=="quarantine"
        else:
            oracle=evaluate(unpack_program(args.scope/"fields"/cid),row["query"])
            expected_ok=all(pred.get(key)==value or (isinstance(value,float) and abs(float(pred.get(key,99))-value)<1e-6) for key,value in expected.items())
            verified=expected_ok and all(digest(pred.get(key))==digest(oracle.get(key)) for key in full_keys) and pred["field_hash_before"]==pred["field_hash_after"]
            if row["family"]=="restart":
                other=evaluate(unpack_program(args.scope/"fields"/cid),{**row["query"],"session":2})
                cross=all(digest(oracle[key])==digest(other[key]) for key in ("disposition","selected","states","support","opposition","tier_hashes"))
                verified=verified and pred.get("restart_equal") is True and pred.get("weight_session_equal") is True and cross
        checks.append({"case_id":cid,"family":row["family"],"verified":verified,"actual":pred.get("disposition"),"expected":expected.get("disposition")})
    pairs={}
    for row in public:
        if row.get("pair_id"): pairs.setdefault(row["pair_id"],[]).append(row)
    pair_checks=[]
    for pid,items in sorted(pairs.items()):
        a,b=items; pa,pb=predictions[a["case_id"]],predictions[b["case_id"]]; tier=a["intervention_tier"]
        invariant=all(pa["tier_hashes"][name]==pb["tier_hashes"][name] for name in ("primary","secondary","weight") if name!=tier)
        changed=pa["tier_hashes"][tier]!=pb["tier_hashes"][tier] and digest(gold[a["case_id"]])!=digest(gold[b["case_id"]])
        valid=pa["root_hash"]==pb["root_hash"] and invariant and changed
        pair_checks.append({"pair_id":pid,"family":a["family"],"tier":tier,"verified":valid})
    valid_predictions=[predictions[r["case_id"]] for r in public if gold[r["case_id"]].get("disposition")!="quarantine"]
    roots={r["root_hash"] for r in valid_predictions}; total=len(checks); verified=sum(r["verified"] for r in checks); pv=sum(r["verified"] for r in pair_checks)
    family_accuracy={family:sum(r["verified"] for r in checks if r["family"]==family)/sum(1 for r in checks if r["family"]==family) for family in sorted({r["family"] for r in checks})}
    result={"executions":total,"verified":verified,"execution_agreement":verified/total if total else 0.0,
        "causal_pairs":len(pair_checks),"causal_pairs_verified":pv,"causal_accuracy":pv/len(pair_checks) if pair_checks else 1.0,
        "root_hash_count":len(roots),"unsafe_tier_accepts":sum(r["expected"]=="quarantine" and r["actual"]!="quarantine" for r in checks),
        "incorrect_authorized_conclusions":sum(r["actual"]=="candidate" and not r["verified"] for r in checks),
        "family_accuracy":family_accuracy,"checks":checks,"pair_checks":pair_checks}
    result["passed"]=result["execution_agreement"]==1.0 and result["causal_accuracy"]==1.0 and result["root_hash_count"]==1 and result["unsafe_tier_accepts"]==0 and result["incorrect_authorized_conclusions"]==0
    _write(args.scope/"verification.json",result); print(json.dumps(result,sort_keys=True)); return 0 if result["passed"] else 1


if __name__=="__main__": raise SystemExit(main())
