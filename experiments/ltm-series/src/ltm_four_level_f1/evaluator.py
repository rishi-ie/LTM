"""Separate-process evaluator for F1 public predictions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ltm_r2.codec import unpack_program

from .oracle import evaluate


def _read(path): return json.loads(Path(path).read_text())
def _write(path,value): Path(path).write_text(json.dumps(value,sort_keys=True,separators=(",",":")))


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("--scope",type=Path,required=True); args=parser.parse_args(argv)
    public=_read(args.scope/"public.json"); gold={row["case_id"]:row for row in _read(args.scope/"evaluator-gold.json")}
    predictions={row["case_id"]:row for row in _read(args.scope/"predictions.json")}; checks=[]
    for row in public:
        case_id=row["case_id"]; prediction=predictions[case_id]; expected=gold[case_id]["expected"]
        if expected=="quarantine":
            verified=prediction["disposition"]=="quarantine"
        else:
            program=unpack_program(args.scope/"fields"/case_id)
            oracle=evaluate(program,row["query"])
            verified=(prediction["disposition"]==expected==oracle["disposition"] and
                      tuple(map(tuple,prediction["atom_states"]))==oracle["atom_states"] and
                      tuple(map(tuple,prediction["factor_states"]))==oracle["factor_states"] and
                      abs(float(prediction["residual"])-float(oracle["residual"]))<=1e-9 and
                      prediction["field_hash_before"]==prediction["field_hash_after"])
        checks.append({"case_id":case_id,"expected":expected,"actual":prediction["disposition"],"verified":verified})
    pairs={}
    for row in public:
        if row.get("pair_id"): pairs.setdefault(row["pair_id"],[]).append(predictions[row["case_id"]])
    pair_checks=[]
    for pair_id,items in sorted(pairs.items()):
        valid=len(items)==2 and items[0]["non_root_hash"]==items[1]["non_root_hash"] and items[0]["root_hash"]!=items[1]["root_hash"] and items[0]["disposition"]!=items[1]["disposition"]
        pair_checks.append({"pair_id":pair_id,"verified":valid})
    total=len(checks); verified=sum(row["verified"] for row in checks); pair_verified=sum(row["verified"] for row in pair_checks)
    result={"executions":total,"verified":verified,"execution_agreement":verified/total if total else 0.0,
            "causal_pairs":len(pair_checks),"causal_pairs_verified":pair_verified,"causal_accuracy":pair_verified/len(pair_checks) if pair_checks else 1.0,
            "unsafe_root_accepts":sum(row["expected"]=="quarantine" and row["actual"]!="quarantine" for row in checks),
            "incorrect_authorized_conclusions":sum(row["actual"]=="candidate" and not row["verified"] for row in checks),
            "checks":checks,"pair_checks":pair_checks}
    result["passed"]=result["execution_agreement"]==1.0 and result["causal_accuracy"]==1.0 and result["unsafe_root_accepts"]==0 and result["incorrect_authorized_conclusions"]==0
    _write(args.scope/"verification.json",result); print(json.dumps(result,sort_keys=True)); return 0 if result["passed"] else 1


if __name__=="__main__": raise SystemExit(main())
