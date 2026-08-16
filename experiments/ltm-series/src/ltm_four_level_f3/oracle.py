"""Evaluator-owned F3 projection and state reconstruction; imports no F3 runtime/compiler."""

from __future__ import annotations

import json,struct
from typing import Any

from ltm_r2.codebook import AXIS_CODES, CLASS_CODES, ROLE_CODES
from ltm_r2.codec import digest

ATOM,FACT,IDENTITY=6700,6701,6702
OPERATORS={"if_all_then":6710,"if_any_then":6711}


def f32(value): return struct.unpack("<f",struct.pack("<f",float(value)))[0]


def normalize(root):
    value=json.loads(json.dumps(root,sort_keys=True)); value["dimensions"]=sorted(value["dimensions"],key=lambda r:r["name"]); value["instructions"]=sorted(value["instructions"]); value["projection"]["coordinates"]=sorted(value["projection"]["coordinates"])
    for row in value["primary_kinds"].values(): row["required_fields"]=sorted(row["required_fields"])
    return value


def hashes(root):
    value=normalize(root); projection=value["projection"]; dimensions=tuple((r["name"],r["type"]) for r in value["dimensions"]); kinds=tuple(sorted((name,row["unit_class"],tuple(row["required_fields"])) for name,row in value["primary_kinds"].items()))
    root_hash=digest({key:value[key] for key in ("root_template_revision","primitive_bank","dimensions","primary_kinds","projection","optimizer","instructions","tenant_id","reality_id")})
    contract={"bank":value["primitive_bank"],"dimensions":dimensions,"kinds":kinds,"projection":projection,"instructions":tuple(value["instructions"])}; optimizer=tuple(sorted(value["optimizer"].items()))
    return root_hash,digest(contract),digest(optimizer),tuple((name,digest(value[name])) for name in ("dimensions","primary_kinds","projection","optimizer","instructions"))


def source_hash(source,input_order="unordered"):
    value={key:item for key,item in source.items() if key not in {"source_hash","units"}}; rows=json.loads(json.dumps(source.get("units",[]),sort_keys=True))
    if input_order=="unordered":
        for row in rows:
            if isinstance(row.get("inputs"),list): row["inputs"]=sorted(row["inputs"])
    value["units"]=sorted(rows,key=lambda row:row.get("source_unit_id","")); return digest(value)


def projection(root,source):
    value=normalize(root); proj=value["projection"]; kinds=value["primary_kinds"]; units=[]; ports=[]; coordinates=[]; keys=set()
    for row in source["units"]:
        if row["kind"]=="foundational_fact": keys.add(row["key"])
        if row["kind"]=="reasoning_policy": keys.update(row["inputs"]); keys.add(row["outcome"])
    atom_ids={key:"atom:"+key for key in sorted(keys)}
    for key in sorted(keys): units.append((atom_ids[key],CLASS_CODES["content"],ATOM,0,0))
    for row in sorted(source["units"],key=lambda x:x["source_unit_id"]):
        uid=row["source_unit_id"]; kind=row["kind"]
        if kind=="identity": units.append((uid,CLASS_CODES[kinds[kind]["unit_class"]],IDENTITY,0,0)); continue
        start_ports=len(ports)
        if kind=="foundational_fact": ports.append((uid,ROLE_CODES[proj["output_role"]],0,atom_ids[row["key"]])); semantic=FACT
        else:
            inputs=list(row["inputs"])
            if proj["input_order"]=="unordered": inputs=sorted(inputs)
            for ordinal,key in enumerate(inputs): ports.append((uid,ROLE_CODES[proj["input_role"]],ordinal,atom_ids[key]))
            ports.append((uid,ROLE_CODES[proj["output_role"]],len(inputs),atom_ids[row["outcome"]])); semantic=OPERATORS[proj["operator"]]
        polarity=row.get("polarity",proj["polarity_default"]); authority=float(row.get("authority",1.0)) if proj["authority_mode"]=="copy_scalar" else float(proj["authority_constant"])
        start_coordinates=len(coordinates)
        for axis in proj["coordinates"]:
            if axis=="polarity": coordinates.append((uid,AXIS_CODES[axis],1 if polarity=="positive" else 2,None))
            elif axis=="authority": coordinates.append((uid,AXIS_CODES[axis],0,f32(authority)))
            elif axis=="confidence": coordinates.append((uid,AXIS_CODES[axis],0,f32(row["confidence"])))
            else: coordinates.append((uid,AXIS_CODES[axis],1,None))
        units.append((uid,CLASS_CODES[kinds[kind]["unit_class"]],semantic,len(coordinates)-start_coordinates,len(ports)-start_ports))
    return digest({"units":units,"ports":ports,"coordinates":coordinates})


def evaluate(root,source,query):
    value=normalize(root); proj=value["projection"]; config=value["optimizer"]; root_hash,contract_hash,optimizer_hash,sections=hashes(root)
    keys=set(); facts=[]; factors=[]
    for row in source["units"]:
        if row["kind"]=="foundational_fact":
            keys.add(row["key"]); pol=1 if row.get("polarity",proj["polarity_default"])=="positive" else -1; authority=float(row.get("authority",1.0)) if proj["authority_mode"]=="copy_scalar" else float(proj["authority_constant"]); facts.append((row["source_unit_id"],row["key"],pol,f32(authority)))
        elif row["kind"]=="reasoning_policy":
            inputs=tuple(sorted(row["inputs"])) if proj["input_order"]=="unordered" else tuple(row["inputs"]); keys.update(inputs); keys.add(row["outcome"]); pol=1 if row.get("polarity",proj["polarity_default"])=="positive" else -1; authority=float(row.get("authority",1.0)) if proj["authority_mode"]=="copy_scalar" else float(proj["authority_constant"]); factors.append((row["source_unit_id"],proj["operator"],inputs,row["outcome"],pol,f32(authority)))
    states={(key,pol):0.0 for key in keys for pol in (-1,1)}; supports={key:set() for key in states}
    for uid,key,pol,authority in facts:
        score=authority*float(config["primary_weight"]); states[(key,pol)]=max(states[(key,pol)],score); supports[(key,pol)].add(uid)
    for key,pol in query.get("assumptions",()): states[(key,int(pol))]=1.0; supports[(key,int(pol))].add("request:"+key)
    trace=[]
    for depth in range(int(config["maximum_sweeps"])):
        nxt=dict(states); ns={key:set(rows) for key,rows in supports.items()}
        for uid,operator,inputs,outcome,pol,authority in factors:
            vals=[states[(key,1)] for key in inputs]; base=max(vals) if operator=="if_any_then" or config["conjunction"]=="quorum" else min(vals); score=min(1.0,base*authority*float(config["primary_weight"])*(float(config["path_decay"])**depth))
            if score>nxt[(outcome,pol)]: nxt[(outcome,pol)]=score; ns[(outcome,pol)]={uid}|set().union(*(supports[(key,1)] for key in inputs))
        delta=max((abs(nxt[k]-states[k]) for k in states),default=0.0); states,supports=nxt,ns; trace.append(digest((depth,tuple(sorted(states.items())))))
        if delta<1e-12: break
    target=query["target"]
    if target not in keys: disposition,selected,reason,pos,neg="unknown",None,"TARGET_UNSUPPORTED",0.0,0.0
    else:
        pos,neg=states[(target,1)],states[(target,-1)]; threshold=float(config["candidate_threshold"]); margin=float(config["alternative_margin"])
        if max(pos,neg)<threshold: disposition,selected,reason="unknown",None,"INSUFFICIENT_SUPPORT"
        elif pos>=threshold and neg>=threshold and abs(pos-neg)<=margin: disposition,selected,reason="alternatives",None,"CONFLICT_WITHIN_MARGIN"
        elif abs(pos-neg)>margin: disposition,selected,reason="candidate",1 if pos>neg else -1,"VERIFIED"
        else: disposition,selected,reason="unknown",None,"INSUFFICIENT_MARGIN"
    chosen=selected or (1 if pos>=neg else -1)
    return {"disposition":disposition,"selected":selected,"reason":reason,"states":tuple((key,states[(key,1)],states[(key,-1)]) for key in sorted(keys)),"trace":tuple(trace),"support":tuple(sorted(supports.get((target,chosen),set()))),"opposition":tuple(sorted(supports.get((target,-chosen),set()))),"tension":min(pos,neg),"root_hash":root_hash,"compiler_contract_hash":contract_hash,"optimizer_hash":optimizer_hash,"projection_signature":projection(root,source),"query_id":query["query_id"],"section_hashes":sections,"source_hash":source_hash(source,proj["input_order"])}
