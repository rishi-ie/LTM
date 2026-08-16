"""Closed bootstrap kernel: Root data selects compilation and optimizer primitives."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from ltm_r2.codebook import AXIS_CODES, CLASS_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import digest, make_program, pack_program, unpack_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneCoordinate, MumbranePort, MumbraneProgram, MumbraneUnit

ROOT_FLAG, PRIMARY_FLAG = 1, 2
ROOT_DECLARATION = 6600
ATOM, FACT, IDENTITY = 6700, 6701, 6702
OPERATORS = {"if_all_then": 6710, "if_any_then": 6711}
OPERATORS_BY_CODE = {value:key for key,value in OPERATORS.items()}
PRIMITIVE_BANK = "parasite-primitives/1"
INSTRUCTIONS = frozenset({"emit_unit","emit_atom","emit_coordinate","bind_one","bind_each","copy_string",
    "copy_enum","copy_scalar","use_constant","require_field","require_tier","require_scope","archive_provenance"})
DIMENSION_TYPES = {"polarity":"enum","authority":"scalar","confidence":"scalar","source":"provenance"}
REQUIRED_OPTIMIZER = frozenset({"lane","conjunction","candidate_threshold","alternative_margin","path_decay","maximum_sweeps","primary_weight"})
REQUIRED_KINDS = frozenset({"identity","foundational_fact","reasoning_policy"})


def canonical(value: Any) -> str:
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True)


def source_hash(source: dict[str,Any], input_order: str = "unordered") -> str:
    value={key:item for key,item in source.items() if key not in {"source_hash","units"}}
    rows=json.loads(canonical(source.get("units",[])))
    if input_order=="unordered":
        for row in rows:
            if isinstance(row.get("inputs"),list): row["inputs"]=sorted(row["inputs"])
    value["units"]=sorted(rows,key=lambda row:row.get("source_unit_id",""))
    return digest(value)


@dataclass(frozen=True,slots=True)
class BootstrapProfile:
    profile_id: str
    primitive_bank: str
    dimensions: tuple[tuple[str,str],...]
    kinds: tuple[tuple[str,str,tuple[str,...]],...]
    operator: str
    input_role: str
    output_role: str
    coordinates: tuple[str,...]
    authority_mode: str
    authority_constant: float | None
    polarity_default: str
    input_order: str
    optimizer: tuple[tuple[str,Any],...]
    root_hash: str
    compiler_contract_hash: str
    optimizer_hash: str
    section_hashes: tuple[tuple[str,str],...]

    def optimizer_dict(self): return dict(self.optimizer)


def _validate_root(template: dict[str,Any]) -> None:
    required={"root_template_revision","profile_id","primitive_bank","dimensions","primary_kinds","projection","optimizer","instructions","tenant_id","reality_id","source_id","source_text"}
    if set(template)!=required: raise ValueError("ROOT_TEMPLATE_INCOMPLETE")
    if template["root_template_revision"]!="root-bootstrap/1" or template["primitive_bank"]!=PRIMITIVE_BANK: raise ValueError("ROOT_META_SCHEMA_INVALID")
    if not all(isinstance(template[x],str) and template[x] for x in ("profile_id","tenant_id","reality_id","source_id","source_text")): raise ValueError("ROOT_IDENTITY_INVALID")
    instructions=template["instructions"]
    if not isinstance(instructions,list) or not instructions or set(instructions)-INSTRUCTIONS: raise ValueError("ROOT_INSTRUCTION_INVALID")
    dimensions=template["dimensions"]
    if not isinstance(dimensions,list) or not dimensions: raise ValueError("ROOT_DIMENSIONS_REQUIRED")
    seen=set()
    for row in dimensions:
        if not isinstance(row,dict) or set(row)!={"name","type"} or row.get("name") in seen or DIMENSION_TYPES.get(row.get("name"))!=row.get("type"): raise ValueError("ROOT_DIMENSION_INVALID")
        seen.add(row["name"])
    if not {"polarity","authority","source"}<=seen: raise ValueError("ROOT_DIMENSIONS_REQUIRED")
    kinds=template["primary_kinds"]
    if not isinstance(kinds,dict) or set(kinds)!=REQUIRED_KINDS: raise ValueError("ROOT_PRIMARY_KINDS_REQUIRED")
    for name,row in kinds.items():
        if not isinstance(row,dict) or set(row)!={"unit_class","required_fields"}: raise ValueError("ROOT_KIND_SCHEMA_INVALID")
        if row["unit_class"] not in CLASS_CODES or not isinstance(row["required_fields"],list): raise ValueError("ROOT_KIND_SCHEMA_INVALID")
    projection=template["projection"]
    if not isinstance(projection,dict) or set(projection)!={"operator","input_role","output_role","coordinates","authority_mode","authority_constant","polarity_default","input_order"}: raise ValueError("ROOT_PROJECTION_INCOMPLETE")
    if projection["operator"] not in OPERATORS or projection["input_role"] not in ROLE_CODES or projection["output_role"] not in ROLE_CODES: raise ValueError("ROOT_PRIMITIVE_UNKNOWN")
    if projection["input_role"]==projection["output_role"]: raise ValueError("ROOT_PORT_CARDINALITY_INVALID")
    if not isinstance(projection["coordinates"],list) or not set(projection["coordinates"])<=seen or not {"polarity","authority","source"}<=set(projection["coordinates"]): raise ValueError("ROOT_COORDINATE_SCHEMA_INVALID")
    if projection["authority_mode"] not in {"copy_scalar","use_constant"}: raise ValueError("ROOT_PROJECTION_INVALID")
    constant=projection["authority_constant"]
    if projection["authority_mode"]=="use_constant" and (not isinstance(constant,(int,float)) or not 0<=float(constant)<=1): raise ValueError("ROOT_PROJECTION_INVALID")
    if projection["authority_mode"]=="copy_scalar" and constant is not None: raise ValueError("ROOT_PROJECTION_INVALID")
    if projection["polarity_default"] not in {"positive","negative"} or projection["input_order"] not in {"ordered","unordered"}: raise ValueError("ROOT_PROJECTION_INVALID")
    optimizer=template["optimizer"]
    if not isinstance(optimizer,dict) or set(optimizer)!=REQUIRED_OPTIMIZER: raise ValueError("ROOT_OPTIMIZER_INCOMPLETE")
    if optimizer["lane"]!="signed_energy_v1" or optimizer["conjunction"] not in {"all","quorum"}: raise ValueError("ROOT_OPTIMIZER_INVALID")
    for name in ("candidate_threshold","alternative_margin","path_decay","primary_weight"):
        if not isinstance(optimizer[name],(int,float)) or not 0<=float(optimizer[name])<=1: raise ValueError("ROOT_OPTIMIZER_INVALID")
    if not isinstance(optimizer["maximum_sweeps"],int) or not 1<=optimizer["maximum_sweeps"]<=256: raise ValueError("ROOT_OPTIMIZER_INVALID")


def _root_program(template: dict[str,Any]) -> MumbraneProgram:
    declarations={
        "meta":{"revision":template["root_template_revision"],"primitive_bank":template["primitive_bank"]},
        "dimensions":template["dimensions"],"primary_kinds":template["primary_kinds"],
        "projection":template["projection"],"optimizer":template["optimizer"],"instructions":template["instructions"],
    }
    units=[]
    for name,value in sorted(declarations.items()):
        units.append(MumbraneUnit(f"root:{name}",MUMBRANE_SCHEMA,CLASS_CODES["constraint"],ROOT_DECLARATION,
            feature_mask("context","provenance","identity","integrity"),0,0,0,0,None,1.0,ROOT_FLAG,digest((name,value))))
    symbols=tuple(sorted({u.unit_id for u in units}|{"root"}))
    return make_program(tuple(units),(),(),(),(),symbols,((template["source_id"],canonical(template)),))


def _normalized_root(template: dict[str,Any]) -> dict[str,Any]:
    value=json.loads(canonical(template))
    value["dimensions"]=sorted(value["dimensions"],key=lambda row:row["name"])
    value["instructions"]=sorted(value["instructions"])
    value["projection"]["coordinates"]=sorted(value["projection"]["coordinates"])
    for row in value["primary_kinds"].values(): row["required_fields"]=sorted(row["required_fields"])
    return value


def _template_from_root_program(program: MumbraneProgram) -> dict[str,Any]:
    if len(program.source_archive)!=1: raise ValueError("ROOT_ARCHIVE_INVALID")
    template=json.loads(program.source_archive[0][1]); declarations={"meta":{"revision":template["root_template_revision"],"primitive_bank":template["primitive_bank"]},"dimensions":template["dimensions"],"primary_kinds":template["primary_kinds"],"projection":template["projection"],"optimizer":template["optimizer"],"instructions":template["instructions"]}
    units={u.unit_id:u for u in program.units}
    if set(units)!={"root:"+name for name in declarations}: raise ValueError("ROOT_MUMBRANE_SET_INVALID")
    for name,value in declarations.items():
        unit=units["root:"+name]
        if unit.semantic_sha256!=digest((name,value)) or unit.unit_class_code!=CLASS_CODES["constraint"] or unit.port_count: raise ValueError("ROOT_MUMBRANE_INVALID")
    return template


def compile_root(template: dict[str,Any], destination: Path | None = None) -> tuple[BootstrapProfile,MumbraneProgram]:
    _validate_root(template); normalized=_normalized_root(template); program=_root_program(normalized)
    if destination is not None:
        pack_program(destination,program); program=unpack_program(destination)
    normalized=_template_from_root_program(program); _validate_root(normalized)
    root_hash=digest({key:normalized[key] for key in ("root_template_revision","primitive_bank","dimensions","primary_kinds","projection","optimizer","instructions","tenant_id","reality_id")})
    projection=normalized["projection"]; dimensions=tuple((r["name"],r["type"]) for r in normalized["dimensions"])
    kinds=tuple(sorted((name,row["unit_class"],tuple(row["required_fields"])) for name,row in normalized["primary_kinds"].items()))
    contract={"bank":normalized["primitive_bank"],"dimensions":dimensions,"kinds":kinds,"projection":projection,"instructions":tuple(normalized["instructions"])}
    optimizer=tuple(sorted(normalized["optimizer"].items())); section_hashes=tuple((name,digest(normalized[name])) for name in ("dimensions","primary_kinds","projection","optimizer","instructions"))
    profile=BootstrapProfile(normalized["profile_id"],normalized["primitive_bank"],dimensions,kinds,projection["operator"],projection["input_role"],projection["output_role"],tuple(projection["coordinates"]),projection["authority_mode"],None if projection["authority_constant"] is None else float(projection["authority_constant"]),projection["polarity_default"],projection["input_order"],optimizer,root_hash,digest(contract),digest(optimizer),section_hashes)
    return profile,program


def _validate_primary(profile: BootstrapProfile, source: dict[str,Any], tenant: str, reality: str) -> None:
    required={"document_revision","tenant_id","reality_id","source_id","source_text","units"}
    if set(source)!=required or source["document_revision"]!="primary-source/1": raise ValueError("PRIMARY_DOCUMENT_INVALID")
    if source["tenant_id"]!=tenant or source["reality_id"]!=reality: raise ValueError("REALITY_OR_TENANT_ISOLATION")
    if not all(isinstance(source[x],str) and source[x] for x in ("source_id","source_text")) or not isinstance(source["units"],list) or not source["units"]: raise ValueError("PRIMARY_DOCUMENT_INVALID")
    schemas={name:set(fields) for name,_cls,fields in profile.kinds}; ids=set()
    for row in source["units"]:
        if not isinstance(row,dict) or row.get("kind") not in schemas or not isinstance(row.get("source_unit_id"),str) or row["source_unit_id"] in ids: raise ValueError("PRIMARY_KIND_INVALID")
        ids.add(row["source_unit_id"]); missing=schemas[row["kind"]]-set(row)
        if missing: raise ValueError("PRIMARY_FIELD_REQUIRED")
        if row["kind"]=="reasoning_policy" and (not isinstance(row.get("inputs"),list) or not row["inputs"] or not all(isinstance(x,str) and x for x in row["inputs"]) or not isinstance(row.get("outcome"),str) or not row["outcome"]): raise ValueError("PRIMARY_FIELD_TYPE_INVALID")
        if row["kind"]=="foundational_fact" and not isinstance(row.get("key"),str): raise ValueError("PRIMARY_FIELD_TYPE_INVALID")
        if "authority" in row and (not isinstance(row["authority"],(int,float)) or not 0<=float(row["authority"])<=1): raise ValueError("PRIMARY_FIELD_TYPE_INVALID")


def compile_primary(profile: BootstrapProfile, source: dict[str,Any], *, tenant: str, reality: str, destination: Path | None = None) -> tuple[MumbraneProgram,dict[str,Any]]:
    _validate_primary(profile,source,tenant,reality)
    classes={name:CLASS_CODES[cls] for name,cls,_fields in profile.kinds}; units=[]; ports=[]; coords=[]
    keys=set()
    for row in source["units"]:
        if row["kind"]=="foundational_fact": keys.add(row["key"])
        if row["kind"]=="reasoning_policy": keys.update(row["inputs"]); keys.add(row["outcome"])
    atom_index={}
    for key in sorted(keys):
        atom_index[key]=len(units); units.append(MumbraneUnit("atom:"+key,MUMBRANE_SCHEMA,CLASS_CODES["content"],ATOM,feature_mask("content","identity","integrity"),len(ports),0,len(coords),0,None,1.0,PRIMARY_FLAG,digest(("atom",key))))
    trace=[]
    for row in sorted(source["units"],key=lambda x:x["source_unit_id"]):
        kind=row["kind"]; uid=row["source_unit_id"]
        if kind=="identity":
            units.append(MumbraneUnit(uid,MUMBRANE_SCHEMA,classes[kind],IDENTITY,feature_mask("identity","provenance","integrity"),len(ports),0,len(coords),0,None,1.0,PRIMARY_FLAG,digest((kind,row))))
            trace.append((uid,"emit_unit","identity")); continue
        index=len(units); port_start=len(ports)
        if kind=="foundational_fact": ports.append(MumbranePort(index,ROLE_CODES[profile.output_role],0,atom_index[row["key"]])); semantic=FACT
        else:
            inputs=list(row["inputs"])
            if profile.input_order=="unordered": inputs=sorted(inputs)
            for ordinal,key in enumerate(inputs):
                if key not in atom_index: raise ValueError("PRIMARY_PORT_TARGET_INVALID")
                ports.append(MumbranePort(index,ROLE_CODES[profile.input_role],ordinal,atom_index[key]))
            if row["outcome"] not in atom_index: raise ValueError("PRIMARY_PORT_TARGET_INVALID")
            ports.append(MumbranePort(index,ROLE_CODES[profile.output_role],len(inputs),atom_index[row["outcome"]])); semantic=OPERATORS[profile.operator]
        coordinate_start=len(coords); polarity=row.get("polarity",profile.polarity_default)
        authority=float(row.get("authority",1.0)) if profile.authority_mode=="copy_scalar" else float(profile.authority_constant)
        for axis in profile.coordinates:
            if axis=="polarity": coords.append(MumbraneCoordinate(index,AXIS_CODES[axis],1 if polarity=="positive" else 2))
            elif axis=="authority": coords.append(MumbraneCoordinate(index,AXIS_CODES[axis],0,authority))
            elif axis=="confidence":
                if "confidence" not in row: raise ValueError("PRIMARY_FIELD_REQUIRED")
                coords.append(MumbraneCoordinate(index,AXIS_CODES[axis],0,float(row["confidence"])))
            elif axis=="source": coords.append(MumbraneCoordinate(index,AXIS_CODES[axis],1))
        mask=feature_mask("operator","role","context","provenance","identity","integrity") if kind=="reasoning_policy" else feature_mask("content","context","provenance","identity","integrity")
        semantic_row=json.loads(canonical(row))
        if kind=="reasoning_policy" and profile.input_order=="unordered": semantic_row["inputs"]=sorted(semantic_row["inputs"])
        units.append(MumbraneUnit(uid,MUMBRANE_SCHEMA,classes[kind],semantic,mask,port_start,len(ports)-port_start,coordinate_start,len(coords)-coordinate_start,None,authority,PRIMARY_FLAG,digest((kind,semantic_row,profile.compiler_contract_hash))))
        trace.extend(((uid,"emit_unit",kind),(uid,"emit_coordinate",tuple(profile.coordinates)),(uid,"bind_each" if kind=="reasoning_policy" else "bind_one",profile.input_role if kind=="reasoning_policy" else profile.output_role)))
    symbols=tuple(sorted({u.unit_id for u in units}|{"primary"})); program=make_program(tuple(units),tuple(ports),tuple(coords),(),(),symbols,((source["source_id"],source["source_text"]),))
    if destination is not None:
        pack_program(destination,program); program=unpack_program(destination)
    source_semantic=source_hash(source,profile.input_order); generation=digest((profile.root_hash,profile.compiler_contract_hash,source_semantic,program.substrate_sha256))
    meta={"source_hash":source_semantic,"primary_generation":generation,"projection_signature":projection_signature(program),"trace":tuple(trace)}
    return program,meta


def projection_signature(program: MumbraneProgram) -> str:
    payload={"units":[(u.unit_id,u.unit_class_code,u.semantic_code,u.coordinate_count,u.port_count) for u in program.units],
        "ports":[(program.units[p.source_unit_index].unit_id,p.role_code,p.ordinal,program.units[p.target_unit_index].unit_id) for p in program.ports],
        "coordinates":[(program.units[c.unit_index].unit_id,c.axis_code,c.value_code,c.scalar_value) for c in program.coordinates]}
    return digest(payload)


def _axis(program,index,name):
    rows=[c for c in program.coordinates if c.unit_index==index and c.axis_code==AXIS_CODES[name]]
    if len(rows)!=1: raise ValueError("PRIMARY_COORDINATE_INVALID")
    return rows[0]


def execute(profile: BootstrapProfile, program: MumbraneProgram, request: dict[str,Any]) -> dict[str,Any]:
    if request.get("tenant_id")!="tenant-a" or request.get("reality_id")!="reality-a": raise ValueError("REALITY_OR_TENANT_ISOLATION")
    atoms={i:u.unit_id.removeprefix("atom:") for i,u in enumerate(program.units) if u.semantic_code==ATOM}; keys=set(atoms.values()); target=str(request["target"])
    states={(key,pol):0.0 for key in keys for pol in (-1,1)}; support={key:set() for key in states}; factors=[]
    for i,u in enumerate(program.units):
        if u.semantic_code==FACT:
            selected=program.ports[u.port_start:u.port_start+u.port_count]; outcomes=[atoms[p.target_unit_index] for p in selected if p.role_code==ROLE_CODES[profile.output_role]]
            if len(outcomes)!=1: raise ValueError("PRIMARY_PORT_INVALID")
            pol=1 if _axis(program,i,"polarity").value_code==1 else -1; authority=float(_axis(program,i,"authority").scalar_value)
            score=authority*float(profile.optimizer_dict()["primary_weight"]); states[(outcomes[0],pol)]=max(states[(outcomes[0],pol)],score); support[(outcomes[0],pol)].add(u.unit_id)
        elif u.semantic_code in OPERATORS_BY_CODE:
            selected=program.ports[u.port_start:u.port_start+u.port_count]; inputs=tuple(atoms[p.target_unit_index] for p in selected if p.role_code==ROLE_CODES[profile.input_role]); outcomes=[atoms[p.target_unit_index] for p in selected if p.role_code==ROLE_CODES[profile.output_role]]
            if not inputs or len(outcomes)!=1: raise ValueError("PRIMARY_PORT_INVALID")
            pol=1 if _axis(program,i,"polarity").value_code==1 else -1; authority=float(_axis(program,i,"authority").scalar_value)
            factors.append((u.unit_id,OPERATORS_BY_CODE[u.semantic_code],inputs,outcomes[0],pol,authority))
    for key,polarity in request.get("assumptions",()):
        if key not in keys: raise ValueError("QUERY_ASSUMPTION_UNKNOWN")
        states[(key,int(polarity))]=1.0; support[(key,int(polarity))].add("request:"+key)
    config=profile.optimizer_dict(); trace=[]
    for depth in range(int(config["maximum_sweeps"])):
        nxt=dict(states); ns={key:set(value) for key,value in support.items()}
        for uid,operator,inputs,outcome,pol,authority in factors:
            values=[states[(key,1)] for key in inputs]; base=max(values) if operator=="if_any_then" or config["conjunction"]=="quorum" else min(values)
            score=min(1.0,base*authority*float(config["primary_weight"])*(float(config["path_decay"])**depth))
            if score>nxt[(outcome,pol)]: nxt[(outcome,pol)]=score; ns[(outcome,pol)]={uid}|set().union(*(support[(key,1)] for key in inputs))
        delta=max((abs(nxt[k]-states[k]) for k in states),default=0.0); states,support=nxt,ns; trace.append(digest((depth,tuple(sorted(states.items())))))
        if delta<1e-12: break
    if target not in keys: disposition,selected,reason="unknown",None,"TARGET_UNSUPPORTED"; pos=neg=0.0
    else:
        pos,neg=states[(target,1)],states[(target,-1)]; threshold=float(config["candidate_threshold"]); margin=float(config["alternative_margin"])
        if max(pos,neg)<threshold: disposition,selected,reason="unknown",None,"INSUFFICIENT_SUPPORT"
        elif pos>=threshold and neg>=threshold and abs(pos-neg)<=margin: disposition,selected,reason="alternatives",None,"CONFLICT_WITHIN_MARGIN"
        elif abs(pos-neg)>margin: disposition,selected,reason="candidate",1 if pos>neg else -1,"VERIFIED"
        else: disposition,selected,reason="unknown",None,"INSUFFICIENT_MARGIN"
    chosen=selected or (1 if pos>=neg else -1); before=program.substrate_sha256
    output={"disposition":disposition,"selected":selected,"reason":reason,"states":tuple((key,states[(key,1)],states[(key,-1)]) for key in sorted(keys)),"trace":tuple(trace),
        "support":tuple(sorted(support.get((target,chosen),set()))),"opposition":tuple(sorted(support.get((target,-chosen),set()))),"tension":min(pos,neg),"root_hash":profile.root_hash,
        "compiler_contract_hash":profile.compiler_contract_hash,"optimizer_hash":profile.optimizer_hash,"projection_signature":projection_signature(program),"field_hash_before":before,"field_hash_after":program.substrate_sha256,"query_id":request["query_id"]}
    return {**output,"certificate_hash":digest(output)}
