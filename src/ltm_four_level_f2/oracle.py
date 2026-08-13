"""Independent F2 reconstruction. This module deliberately does not import runtime."""

from __future__ import annotations

from ltm_r2.codebook import ROLE_CODES
from ltm_r2.codec import digest
from ltm_r2.schemas import MumbraneProgram

from .codebook import (ATOM, AUTHORITY_AXIS, CONVERSATION_BRIEF, CONVERSATION_EVIDENCE, CORRECTION,
    FACT, IDENTITY, POLARITY_AXIS, PRIMARY, PROVENANCE_AXIS, ROOT, ROOT_BY_CODE, ROOT_ENUMS_BY_CODE,
    ROOT_VALUE_AXIS, RULE_ALL, RULE_ANY, SECONDARY, SESSION_AXIS, TIER_MASK, TIER_NAMES)

EXPECTED_ROOT={"profile_id":"f2-fixed-root-v1","active_operators":"both","conjunction_mode":"all",
    "source_multiplier":1.0,"path_decay":1.0,"candidate_threshold":0.5,"alternative_margin":0.1,
    "maximum_sweeps":16,"primary_weight":1.0,"secondary_weight":0.85,"weight_weight":0.7,"mandatory_tension":True}


def coord(program,index,axis):
    rows=[row for row in program.coordinates if row.unit_index==index and row.axis_code==axis]
    if len(rows)!=1: raise ValueError("ORACLE_COORDINATE_INVALID")
    return rows[0]


def root(program):
    values={}
    for i,u in enumerate(program.units):
        if u.flags&TIER_MASK!=ROOT: continue
        name=ROOT_BY_CODE.get(u.semantic_code)
        if name is None or name in values or u.port_count: raise ValueError("ORACLE_ROOT_INVALID")
        row=coord(program,i,ROOT_VALUE_AXIS)
        values[name]=ROOT_ENUMS_BY_CODE[name].get(row.value_code) if name in ROOT_ENUMS_BY_CODE else row.scalar_value
    if set(values)!=set(EXPECTED_ROOT): raise ValueError("ORACLE_ROOT_NOT_FIXED")
    for name,expected in EXPECTED_ROOT.items():
        actual=values[name]
        if isinstance(expected,float):
            if abs(float(actual)-expected)>1e-6: raise ValueError("ORACLE_ROOT_NOT_FIXED")
        elif actual!=expected: raise ValueError("ORACLE_ROOT_NOT_FIXED")
    return dict(EXPECTED_ROOT),digest(EXPECTED_ROOT)


def evaluate(program: MumbraneProgram, query: dict):
    if query.get("tenant_id")!="t" or query.get("reality_id")!="r": raise ValueError("ORACLE_ISOLATION")
    cfg,root_hash=root(program); session=int(query.get("session",0))
    atoms={i:u.unit_id.removeprefix("atom:") for i,u in enumerate(program.units) if u.semantic_code==ATOM}
    identities=[u.unit_id.removeprefix("identity:") for u in program.units if u.semantic_code==IDENTITY]
    modes=["brief" if u.semantic_code==CONVERSATION_BRIEF else "evidence" for u in program.units if u.semantic_code in {CONVERSATION_BRIEF,CONVERSATION_EVIDENCE}]
    if len(identities)>1 or len(modes)!=1: raise ValueError("ORACLE_PRIMARY_PROFILE_INVALID")
    corrected=set()
    for i,u in enumerate(program.units):
        if u.semantic_code!=CORRECTION: continue
        if u.flags&TIER_MASK!=SECONDARY: raise ValueError("ORACLE_CORRECTION_TIER")
        if coord(program,i,SESSION_AXIS).value_code!=session: continue
        selected=program.ports[u.port_start:u.port_start+u.port_count]
        if len(selected)!=1: raise ValueError("ORACLE_CORRECTION_PORT")
        corrected.add(program.units[selected[0].target_unit_index].unit_id)
    records=[]
    for i,u in enumerate(program.units):
        if u.semantic_code not in {FACT,RULE_ALL,RULE_ANY}: continue
        tier=TIER_NAMES.get(u.flags&TIER_MASK)
        if tier is None: raise ValueError("ORACLE_TIER")
        if coord(program,i,PROVENANCE_AXIS).value_code!=1: raise ValueError("ORACLE_PROVENANCE")
        sess=int(coord(program,i,SESSION_AXIS).value_code)
        if tier=="secondary" and sess!=session: continue
        if tier!="secondary" and sess!=0: raise ValueError("ORACLE_SCOPE")
        if u.unit_id in corrected: continue
        selected=program.ports[u.port_start:u.port_start+u.port_count]
        pol=1 if coord(program,i,POLARITY_AXIS).value_code==1 else -1; auth=float(coord(program,i,AUTHORITY_AXIS).scalar_value)
        if u.semantic_code==FACT:
            outcomes=[atoms.get(p.target_unit_index) for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            if len(outcomes)!=1 or outcomes[0] is None: raise ValueError("ORACLE_FACT_PORT")
            records.append((u.unit_id,tier,"fact",outcomes[0],pol,auth,(),"",""))
        else:
            inputs=tuple(atoms[p.target_unit_index] for p in selected if p.role_code==ROLE_CODES["premise"] and p.target_unit_index in atoms)
            outcomes=[atoms.get(p.target_unit_index) for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            if not inputs or len(outcomes)!=1 or outcomes[0] is None: raise ValueError("ORACLE_RULE_PORT")
            records.append((u.unit_id,tier,"rule","",pol,auth,inputs,outcomes[0],"if_any_then" if u.semantic_code==RULE_ANY else "if_all_then"))
    target=str(query["target"]); keys={r[3] for r in records if r[2]=="fact"}|{r[7] for r in records if r[2]=="rule"}
    for r in records: keys.update(r[6])
    if target not in keys:
        result={"disposition":"unknown","selected":None,"reason":"TARGET_UNSUPPORTED","states":(),"trace":(),"support":(),"opposition":(),"tension":0.0}
    else:
        states={(key,pol):0.0 for key in keys for pol in (-1,1)}; sources={key:set() for key in states}; trace=[]
        for uid,tier,kind,key,pol,auth,_inputs,_outcome,_op in records:
            if kind!="fact": continue
            score=auth*cfg[tier+"_weight"]*cfg["source_multiplier"]
            if score>=states[(key,pol)]: states[(key,pol)]=score; sources[(key,pol)].add(uid)
        for depth in range(int(cfg["maximum_sweeps"])):
            nxt=dict(states); ns={key:set(value) for key,value in sources.items()}
            for uid,tier,kind,_key,pol,auth,inputs,outcome,op in records:
                if kind!="rule": continue
                values=[states[(key,1)] for key in inputs]; base=max(values) if op=="if_any_then" else min(values)
                score=min(1.0,base*auth*cfg[tier+"_weight"]*(cfg["path_decay"]**depth)); state=(outcome,pol)
                if score>nxt[state]: nxt[state]=score; ns[state]={uid}|set().union(*(sources[(key,1)] for key in inputs))
            delta=max((abs(nxt[k]-states[k]) for k in states),default=0.0); states,sources=nxt,ns
            trace.append(digest((depth,tuple(sorted(states.items())))))
            if delta<1e-12: break
        pos,neg=states[(target,1)],states[(target,-1)]; threshold=cfg["candidate_threshold"]; margin=cfg["alternative_margin"]
        if max(pos,neg)<threshold: disp,selected,reason="unknown",None,"INSUFFICIENT_SUPPORT"
        elif pos>=threshold and neg>=threshold and abs(pos-neg)<=margin: disp,selected,reason="alternatives",None,"CONFLICT_WITHIN_MARGIN"
        elif abs(pos-neg)>margin: disp,selected,reason="candidate",1 if pos>neg else -1,"VERIFIED"
        else: disp,selected,reason="unknown",None,"INSUFFICIENT_MARGIN"
        chosen=selected or (1 if pos>=neg else -1)
        result={"disposition":disp,"selected":selected,"reason":reason,
            "states":tuple((key,states[(key,1)],states[(key,-1)]) for key in sorted(keys)),"trace":tuple(trace),
            "support":tuple(sorted(sources[(target,chosen)])),"opposition":tuple(sorted(sources[(target,-chosen)])),"tension":min(pos,neg)}
    field_hash=digest(tuple(sorted(records)))
    tier_hashes={name:digest(tuple(sorted(u.semantic_sha256 for u in program.units if u.flags&TIER_MASK==code))) for code,name in TIER_NAMES.items()}
    labels={r[0]:r[1] for r in records}; contributors=tuple(sorted(set(result["support"])|set(result["opposition"])))
    response={"identity":identities[0] if identities else "Parasite F2","response_mode":modes[0],**result,
        "contributors":tuple((uid,labels[uid]) for uid in contributors),"root_hash":root_hash,"tier_hashes":tier_hashes,
        "field_hash_before":field_hash,"field_hash_after":field_hash,"substrate_hash":program.substrate_sha256,
        "session":session,"query_id":str(query["query_id"])}
    return {**response,"certificate_hash":digest(response)}
