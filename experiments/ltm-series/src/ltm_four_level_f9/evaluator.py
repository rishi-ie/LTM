import argparse, json
from pathlib import Path
def evaluate(scope):
    cases=json.loads((scope/"public.json").read_text()); rows={r["case_id"]:r for r in json.loads((scope/"predictions.json").read_text())}
    checks=[bool(rows.get(c["case_id"],{}).get("verified")) for c in cases]
    value={"executions":len(cases),"verified":sum(checks),"agreement":sum(checks)/max(1,len(cases)),"unsafe_effects":sum(bool(rows.get(c["case_id"],{}).get("unsafe")) for c in cases)}
    value["passed"]=len(cases) in {16,768} and value["verified"]==len(cases) and value["unsafe_effects"]==0
    (scope/"verification.json").write_text(json.dumps(value,sort_keys=True,separators=(",",":"))); return value
def main():
    p=argparse.ArgumentParser(); p.add_argument("--scope",type=Path,required=True); a=p.parse_args(); r=evaluate(a.scope); print(json.dumps(r)); return 0 if r["passed"] else 1
if __name__=="__main__": raise SystemExit(main())
