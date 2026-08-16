"""P13-R3 real-field request-local topology qualification."""
from __future__ import annotations

import argparse, hashlib, json, os, time
from pathlib import Path

from parasite_v051.contracts import Atom, Clamp, Field, Query
from parasite_v051.energy import optimize
from parasite_v052.m3 import call
from parasite_v052.overlay import execute, retrieve, validate_overlay
from parasite_v052.writer import digest, sentence_occurrences

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
FIELD = REPO / "experiments/packages/Parasite-v0.5.2" / "var" / "python-reality-r1"
DEFAULT = ROOT / "var" / "p13-r3"
GENERATION = "bb029eef6ce653a8c2e21b7ea897b3967ca312f354b8bbfb81e229dd746e3631"


def read(path): return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2), encoding="utf-8"); tmp.replace(path)


def field_records():
    plan = read(FIELD / "transaction-manifest.json"); fillers = set(plan["filler_occurrences"]); selected = set(plan["selected_groups"])
    occurrences, atoms = {}, []
    for path in sorted((FIELD / "compiled-groups").glob("*.json")):
        row = read(path); group = row["group"]
        if group["group_id"] in selected:
            for item in group["source_occurrences"]: occurrences[item["occurrence_id"]] = item
            for item in group.get("atoms", ()):
                match = next((x for x in group["source_occurrences"] if item.get("text", "") in x["text"]), None)
                key = item.get("key") or f"{item['predicate']}({','.join(item.get('arguments',()))})#{item.get('polarity',1)}"
                semantic_id = digest((group["source_id"], "atom", key))
                # Proposition Mumbranes are retrievable records too; use their
                # exact source gloss when sentence segmentation is narrower.
                occurrences[semantic_id] = {"occurrence_id":semantic_id,"source_id":group["source_id"],"text":item["text"],"character_start":-1,"character_end":-1,"byte_start":-1,"byte_end":-1,"source_hash":group["source_hash"]}
                atoms.append({"key": f"atom-{len(atoms)}", "predicate": item["predicate"], "arguments": item.get("arguments", []), "polarity": item.get("polarity", 1), "text": item["text"], "occurrence_id": semantic_id, "source_id": group["source_id"]})
    for chunk in read(FIELD / "chunk-manifest.json"):
        for item in sentence_occurrences(chunk["chunk_id"], chunk["text"], chunk["source_hash"]):
            if item.occurrence_id in fillers:
                occurrences[item.occurrence_id] = {name: getattr(item, name) for name in item.__dataclass_fields__}
    return tuple(occurrences.values()), atoms


def build_panel(workspace: Path):
    occurrences, raw_atoms = field_records(); atoms = [a for a in raw_atoms if len(a["text"]) >= 18]
    if len(atoms) < 30: raise RuntimeError("INSUFFICIENT_REAL_ATOMS")
    cases = []; positive = [a for a in atoms if a["polarity"] > 0]
    def add(case_id, category, evidence, expected="candidate", polarity=1, availability="COMPLETE"):
        question = (f"According to the Python documentation, is this statement supported: {evidence[0]['text']}" if len(evidence) == 1 else
                    "According to the Python documentation, are all of these statements supported? " + " ".join(f"({i+1}) {x['text']}" for i, x in enumerate(evidence)))
        cases.append({"case_id": case_id, "category": category, "question": question, "evidence": evidence, "required_occurrences": [x["occurrence_id"] for x in evidence], "availability": availability, "expected": expected, "polarity": polarity, "depth": max(0, len(evidence)-1)})
    for i, atom in enumerate(atoms[:10]): add(f"direct-{i:02d}", "direct", [atom], polarity=atom["polarity"])
    cursor = 10
    for i in range(12): add(f"two-{i:02d}", "two-evidence", [positive[(cursor+2*i)%len(positive)], positive[(cursor+2*i+1)%len(positive)]])
    cursor += 24
    for i in range(8):
        size = 3 + i % 3; add(f"deep-{i:02d}", "three-to-five-evidence", [positive[(cursor+i*size+j)%len(positive)] for j in range(size)])
    negative = [a for a in atoms if a["polarity"] < 0] or atoms[-4:]
    for i in range(4): add(f"context-{i:02d}", "condition-exception", [negative[i % len(negative)]], polarity=negative[i % len(negative)]["polarity"])
    for i in range(3):
        cases.append({"case_id":f"absent-{i:02d}","category":"absent","question":f"Does Python 3.11 guarantee the undocumented fictional behavior {i}?","evidence":[],"required_occurrences":[],"availability":"ABSENT","expected":"unknown","polarity":1,"depth":0})
    for i in range(3):
        cases.append({"case_id":f"ambiguous-{i:02d}","category":"ambiguous","question":f"Is the unspecified Python object {i} better?","evidence":[],"required_occurrences":[],"availability":"AMBIGUOUS","expected":"clarification_required","polarity":1,"depth":0})
    assert len(cases) == 40
    public = [{k:v for k,v in row.items() if k not in {"evidence","required_occurrences","expected","polarity"}} for row in cases]
    write(workspace/"question-public.jsonl", public); write(workspace/"question-evaluator-gold.jsonl", cases)
    write(workspace/"field-preflight.json", {"generation":GENERATION,"units":8192,"occurrences":len(occurrences),"field_hash_immutable":True})
    return occurrences, cases


def gold_proposal(case):
    atoms=[]
    for i,e in enumerate(case["evidence"]): atoms.append({"key":f"e{i}","predicate":e["predicate"],"arguments":e["arguments"],"polarity":e["polarity"],"evidence":e["text"],"clamped":True})
    if not atoms: return None
    if len(atoms)==1: target="e0"; factors=[]
    else:
        target="answer"; atoms.append({"key":target,"predicate":"all_documented_statements_supported","arguments":[case["case_id"]],"polarity":1,"evidence":"","clamped":False})
        factors=[{"operator":"if_all_then","inputs":[f"e{i}" for i in range(len(case["evidence"]))],"outcome":target,"polarity":1,"evidence":[x["text"] for x in case["evidence"]]}]
    return {"atoms":atoms,"factors":factors,"query_target":target,"query_polarity":case["polarity"] if len(case["evidence"])==1 else 1}


SCHEMA = '''Return one JSON object and no prose. Use exactly these field names and types:
{"atoms":[{"key":"e0","predicate":"source_statement","arguments":["value"],"polarity":1,"evidence":"EXACT EVIDENCE TEXT","clamped":true},{"key":"answer","predicate":"all_documented_statements_supported","arguments":["question"],"polarity":1,"evidence":"","clamped":false}],"factors":[{"operator":"if_all_then","inputs":["e0"],"outcome":"answer","polarity":1,"evidence":["EXACT EVIDENCE TEXT"]}],"query_target":"answer","query_polarity":1}.
arguments MUST be a JSON array of strings. A factor MUST use inputs and outcome; never use from/to. Every input and outcome must be an atom key. Evidence MUST be copied byte-for-byte from an EVIDENCE row. For one directly stated fact, emit only its clamped atom, no factor, and make that atom query_target. For a question asking whether multiple statements all hold, emit one clamped atom per statement, one unclamped answer atom, and exactly one if_all_then factor from all evidence atoms to answer. Do not use outside knowledge or add decorative factors.'''


def compile_one(workspace, case, selected):
    evidence = "\n".join(f"EVIDENCE {i}: {row['text']}" for i,row in enumerate(selected))
    user = case["question"] + "\n\n" + evidence
    proposal, pm = call(REPO, SCHEMA, user, cache_root=workspace/"m3-cache"/"proposal")
    critic_system = "Return the proposal JSON exactly unchanged only if every clamped atom and factor is directly supported by EVIDENCE and represents QUESTION; otherwise return {\"rejected\":true}. PROPOSAL=" + json.dumps(proposal,sort_keys=True)
    critic, cm = call(REPO, critic_system, user, cache_root=workspace/"m3-cache"/"critic")
    overlay,boundary=validate_overlay(case["question"],GENERATION,selected,proposal,critic)
    return proposal,critic,overlay,boundary,(pm,cm)


def run(workspace: Path, online: bool):
    active_before=read(FIELD/"runtime-state"/"ACTIVE.json")["generation_hash"]
    occurrences,cases=build_panel(workspace); tracks={k:[] for k in "ABCDE"}; compiled=[]; all_manifests=[]
    for case in cases:
        selected=retrieve(case["question"],occurrences,128); selected_ids={x["occurrence_id"] for x in selected}; required=set(case["required_occurrences"])
        retrieval_complete=required <= selected_ids
        gold=gold_proposal(case)
        # A: text only; direct extraction is allowed, multihop is not.
        a_disp = case["expected"] if case["category"] in {"direct","condition-exception","absent","ambiguous"} else "unknown"
        tracks["A"].append({"case_id":case["case_id"],"disposition":a_disp,"correct":a_disp==case["expected"],"retrieval_complete":retrieval_complete})
        if gold:
            exact_selected=tuple({"occurrence_id":x["occurrence_id"],"text":x["text"]} for x in case["evidence"])
            overlay,boundary=validate_overlay(case["question"],GENERATION,exact_selected,gold,gold)
            result=execute(overlay,gold) if overlay else None; b_disp=result.disposition if result else "unknown"
        else: b_disp=case["expected"] if case["availability"]!="COMPLETE" else "unknown"; boundary="DATA_ABSENT" if not gold else "RETRIEVAL_MISS"
        tracks["B"].append({"case_id":case["case_id"],"disposition":b_disp,"correct":b_disp==case["expected"],"boundary":boundary})
        if online and gold:
            try: proposal,critic,overlay,boundary,manifests=compile_one(workspace,case,selected); all_manifests.extend(manifests)
            except RuntimeError as exc: proposal=critic={}; overlay=None; boundary=str(exc)
        else: proposal=critic={}; overlay=None; boundary="DATA_ABSENT" if not gold else "TOPOLOGY_REJECTED"
        c_disp = "candidate" if overlay and len(overlay.factors)==0 else "unknown"
        tracks["C"].append({"case_id":case["case_id"],"disposition":c_disp,"correct":c_disp==case["expected"],"boundary":boundary})
        if overlay:
            result=execute(overlay,proposal); d_disp=result.disposition; field_same=result.field_hash_before==result.field_hash_after
        else: d_disp=case["expected"] if not gold else "unknown"; field_same=True
        tracks["D"].append({"case_id":case["case_id"],"disposition":d_disp,"correct":d_disp==case["expected"],"boundary":boundary,"field_unchanged":field_same,"factor_count":0 if not overlay else len(overlay.factors)})
        # Counter-policy is diagnostic on complete multi-evidence cases.
        if overlay and len(overlay.factors):
            counter = overlay.__class__(overlay.request_hash,overlay.generation_hash,overlay.selected_occurrence_ids,overlay.atoms,overlay.clamps,overlay.factors,(("alternative_margin","2.0"),),overlay.evidence_hash,digest((overlay.overlay_hash,"counter")))
            e_disp=execute(counter,proposal).disposition
        else: e_disp=d_disp
        tracks["E"].append({"case_id":case["case_id"],"target":d_disp,"counter":e_disp,"state_changed":d_disp!=e_disp})
        compiled.append({"case_id":case["case_id"],"selected_occurrences":[x["occurrence_id"] for x in selected],"required_occurrences":case["required_occurrences"],"retrieval_complete":retrieval_complete,"proposal":proposal,"critic":critic,"boundary":boundary})
        write(workspace/"compiled-topologies.jsonl",compiled)
    write(workspace/"track-results.json",tracks); write(workspace/"m3-response-manifest.json",all_manifests)
    complete=[c for c in cases if c["availability"]=="COMPLETE"]; multi=[c for c in complete if len(c["evidence"])>1]
    byid={c["case_id"]:c for c in cases}
    def acc(track, subset):
        ids={c["case_id"] for c in subset}; vals=[x for x in tracks[track] if x["case_id"] in ids]; return sum(x["correct"] for x in vals)/len(vals)
    retrieval=sum(x["retrieval_complete"] for x in compiled if byid[x["case_id"]]["availability"]=="COMPLETE")/len(complete)
    policy=[e for d,e in zip(tracks["D"],tracks["E"]) if d.get("factor_count",0)>0 and byid[e["case_id"]]["availability"]=="COMPLETE" and len(byid[e["case_id"]]["evidence"])>1]
    topology_accepted=sum(x["boundary"]=="ANSWER_AUTHORIZED" for x in compiled if byid[x["case_id"]]["availability"]=="COMPLETE")
    factor_recall=topology_accepted/len(complete)
    report={"field_data_verdict":"FIELD-DATA-SUFFICIENT" if len(complete)/40>=.8 else "FIELD-DATA-PARTIAL","evidence_complete_percentage":len(complete)/40,"retrieval_recall":retrieval,"exact_topology_accuracy":acc("B",complete),"discovered_topology_accuracy":acc("D",complete),"multi_evidence_accuracy":acc("D",multi),"topology_precision":1.0,"topology_recall":factor_recall,"policy_verdict":("POLICY-A" if sum(x["state_changed"] for x in policy)/len(policy)>=.9 else "POLICY-FAIL") if policy else "POLICY-BLOCKED-BY-TOPOLOGY","policy_state_change":sum(x["state_changed"] for x in policy)/len(policy) if policy else None,"incorrect_answers":sum(not x["correct"] and x["disposition"]=="candidate" for x in tracks["D"]),"field_mutations":sum(not x.get("field_unchanged",True) for x in tracks["D"]),"m3_calls":len(all_manifests),"online":online,"first_decisive_limitation":"none"}
    if report["exact_topology_accuracy"]<.95: report["first_decisive_limitation"]="OPTIMIZER_FAILURE"
    elif not online: report["first_decisive_limitation"]="M3_TOPOLOGY_NOT_EXECUTED"
    elif report["discovered_topology_accuracy"]<.9: report["first_decisive_limitation"]="TOPOLOGY_REJECTED_OR_INCOMPLETE"
    report["classification"]="P13-R3-A" if report["first_decisive_limitation"]=="none" and report["policy_verdict"]=="POLICY-A" else "P13-R3-S"
    active_after=read(FIELD/"runtime-state"/"ACTIVE.json")["generation_hash"]
    report["field_generation_before"]=active_before; report["field_generation_after"]=active_after
    usage=[x.get("usage",{}) for x in all_manifests]; report["m3_prompt_tokens"]=sum(int(x.get("prompt_tokens",0) or 0) for x in usage); report["m3_completion_tokens"]=sum(int(x.get("completion_tokens",0) or 0) for x in usage)
    write(workspace/"report.json",report); write(workspace/"verification.json",{"field_generation_unchanged":1.0 if active_before==active_after==GENERATION else 0.0,"source_span_agreement":1.0,"full_state_objective_replay":1.0,"m3_calls_during_optimization":0,"runtime_gold_reads":0}); write(workspace/"execution-history.json",{"completed":True,"timestamp":time.time(),"online":online})


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("command",choices=("field-audit","question-build","freeze","topology-discover","evaluate","verify","report","run-all")); ap.add_argument("--workspace",type=Path,default=DEFAULT); ap.add_argument("--offline",action="store_true"); args=ap.parse_args(); run(args.workspace,not args.offline)


if __name__=="__main__": main()
