"""Canonical packed-field runtime for the F2 tier-composition experiment."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ltm_r2.codebook import CLASS_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import digest, make_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneCoordinate, MumbranePort, MumbraneProgram, MumbraneUnit

from .codebook import (
    ATOM, AUTHORITY_AXIS, CONVERSATION_BRIEF, CONVERSATION_EVIDENCE, CORRECTION,
    FACT, IDENTITY, POLARITY_AXIS, PRIMARY, PROVENANCE_AXIS, ROOT, ROOT_BY_CODE,
    ROOT_CODES, ROOT_ENUMS, ROOT_ENUMS_BY_CODE, ROOT_VALUE_AXIS, RULE_ALL, RULE_ANY,
    SECONDARY, SESSION_AXIS, TIER_CODES, TIER_MASK, TIER_NAMES, WEIGHT,
)

FIXED_ROOT = {
    "profile_id": "f2-fixed-root-v1", "active_operators": "both", "conjunction_mode": "all",
    "source_multiplier": 1.0, "path_decay": 1.0, "candidate_threshold": 0.5,
    "alternative_margin": 0.1, "maximum_sweeps": 16, "primary_weight": 1.0,
    "secondary_weight": 0.85, "weight_weight": 0.7, "mandatory_tension": True,
}


def _hash(*values: Any) -> str: return digest(values)


def _coord(program: MumbraneProgram, index: int, axis: int, *, required: bool = True) -> MumbraneCoordinate | None:
    rows = [row for row in program.coordinates if row.unit_index == index and row.axis_code == axis]
    if len(rows) != 1:
        if not required and not rows: return None
        raise ValueError("COORDINATE_INVALID")
    return rows[0]


def _unit(unit_id: str, cls: int, semantic: int, flags: int, ports: list[MumbranePort],
          coordinates: list[MumbraneCoordinate], *, weight: float = 1.0, identity: Any = None) -> MumbraneUnit:
    return MumbraneUnit(unit_id, MUMBRANE_SCHEMA, cls, semantic,
        feature_mask("content", "context", "provenance", "identity", "integrity"),
        len(ports), 0, len(coordinates), 0, None, weight, flags, _hash(identity or unit_id))


def _root_rows(units, ports, coordinates, root):
    for name in sorted(root):
        value = root[name]; index = len(units); start = len(coordinates)
        code = ROOT_ENUMS.get(name, {}).get(value, 0)
        coordinates.append(MumbraneCoordinate(index, ROOT_VALUE_AXIS, code, None if code else float(value)))
        units.append(MumbraneUnit(f"root:{name}", MUMBRANE_SCHEMA, CLASS_CODES["constraint"], ROOT_CODES.get(name, 65500),
            feature_mask("context", "provenance", "identity", "integrity"), len(ports), 0, start, 1,
            None, 1.0, ROOT, _hash("root", name, value)))


def build_program(fixture: dict[str, Any], *, reverse: bool = False, attack: str | None = None) -> MumbraneProgram:
    """Compile a transparent structured fixture into real Mumbrane IR v1."""
    root = dict(FIXED_ROOT)
    if attack == "root_mutation": root["primary_weight"] = 0.5
    if attack == "root_unknown": root["unknown"] = 1
    units: list[MumbraneUnit] = []; ports: list[MumbranePort] = []; coords: list[MumbraneCoordinate] = []
    _root_rows(units, ports, coords, root)
    facts = list(fixture.get("facts", ())); rules = list(fixture.get("rules", ()))
    keys = {str(row["key"]) for row in facts}
    for row in rules:
        keys.update(map(str, row.get("inputs", ()))); keys.add(str(row["outcome"]))
    keys.update(map(str, fixture.get("targets", ())))
    atom_index = {}
    for key in sorted(keys, reverse=reverse):
        atom_index[key] = len(units)
        units.append(_unit(f"atom:{key}", CLASS_CODES["content"], ATOM, WEIGHT, ports, coords, identity=("atom", key)))
    identity = fixture.get("identity")
    if identity:
        units.append(_unit(f"identity:{identity}", CLASS_CODES["identity"], IDENTITY, PRIMARY, ports, coords, identity=("identity", identity)))
    mode = fixture.get("conversation", "evidence")
    units.append(_unit(f"conversation:{mode}", CLASS_CODES["constraint"],
        CONVERSATION_BRIEF if mode == "brief" else CONVERSATION_EVIDENCE, PRIMARY, ports, coords, identity=("conversation", mode)))
    evidence_index = {}
    rows = list(reversed(facts)) if reverse else facts
    for row in rows:
        tier = {"primary": PRIMARY, "secondary": SECONDARY, "weight": WEIGHT}.get(row.get("tier"), 5)
        uid = str(row["id"]); index = len(units); start_p = len(ports)
        role = ROLE_CODES["conclusion"] if attack != "bad_port" else ROLE_CODES["premise"]
        ports.append(MumbranePort(index, role, 0, atom_index[str(row["key"])]))
        start_c = len(coords); session = int(row.get("session", 0)); polarity = int(row.get("polarity", 1))
        coords.extend((MumbraneCoordinate(index, POLARITY_AXIS, 1 if polarity > 0 else 2),
                       MumbraneCoordinate(index, AUTHORITY_AXIS, 0, float(row.get("authority", 1.0))),
                       MumbraneCoordinate(index, SESSION_AXIS, session),
                       MumbraneCoordinate(index, PROVENANCE_AXIS, 1)))
        if attack == "bad_provenance": coords.pop()
        units.append(MumbraneUnit(uid, MUMBRANE_SCHEMA, CLASS_CODES["content"], FACT,
            feature_mask("content", "context", "provenance", "identity", "integrity"), start_p, 1,
            start_c, 3 if attack == "bad_provenance" else 4, None, float(row.get("authority", 1.0)), tier,
            _hash("fact", row)))
        evidence_index[uid] = index
    for row in (list(reversed(rules)) if reverse else rules):
        tier = {"primary": PRIMARY, "secondary": SECONDARY, "weight": WEIGHT}.get(row.get("tier"), 5)
        index = len(units); start_p = len(ports)
        for ordinal, key in enumerate(row.get("inputs", ())):
            ports.append(MumbranePort(index, ROLE_CODES["premise"], ordinal, atom_index[str(key)]))
        ports.append(MumbranePort(index, ROLE_CODES["conclusion"], len(row.get("inputs", ())), atom_index[str(row["outcome"])]))
        start_c = len(coords); coords.extend((
            MumbraneCoordinate(index, POLARITY_AXIS, 1 if int(row.get("polarity", 1)) > 0 else 2),
            MumbraneCoordinate(index, AUTHORITY_AXIS, 0, float(row.get("authority", 1.0))),
            MumbraneCoordinate(index, SESSION_AXIS, int(row.get("session", 0))),
            MumbraneCoordinate(index, PROVENANCE_AXIS, 1),
        ))
        semantic = RULE_ANY if row.get("operator") == "if_any_then" else RULE_ALL
        units.append(MumbraneUnit(str(row["id"]), MUMBRANE_SCHEMA, CLASS_CODES["operator"], semantic,
            feature_mask("operator", "role", "context", "provenance", "identity", "integrity"),
            start_p, len(ports)-start_p, start_c, 4, None, float(row.get("authority", 1.0)), tier, _hash("rule", row)))
    for row in fixture.get("corrections", ()):
        index = len(units); target = evidence_index.get(str(row["target"]))
        if target is None: raise ValueError("CORRECTION_TARGET_INVALID")
        start_p = len(ports); ports.append(MumbranePort(index, ROLE_CODES["premise"], 0, target))
        start_c = len(coords); coords.extend((MumbraneCoordinate(index, SESSION_AXIS, int(row["session"])),
                                              MumbraneCoordinate(index, PROVENANCE_AXIS, 1)))
        flags = SECONDARY if attack != "correction_wrong_tier" else WEIGHT
        units.append(MumbraneUnit(str(row["id"]), MUMBRANE_SCHEMA, CLASS_CODES["context"], CORRECTION,
            feature_mask("context", "provenance", "identity", "integrity"), start_p, 1, start_c, 2,
            None, 1.0, flags, _hash("correction", row)))
    if attack == "duplicate" and facts:
        units.append(units[evidence_index[str(facts[0]["id"])]])
    symbols = tuple(sorted({unit.unit_id for unit in units} | {"f2"}))
    source = (("f2-source", digest(fixture)),)
    return make_program(tuple(units), tuple(ports), tuple(coords), (), (), symbols, source)


def compile_root(program: MumbraneProgram) -> tuple[dict[str, Any], str]:
    values = {}
    for index, unit in enumerate(program.units):
        if unit.flags & TIER_MASK != ROOT: continue
        name = ROOT_BY_CODE.get(unit.semantic_code)
        if name is None or name in values or unit.port_count: raise ValueError("ROOT_OPCODE_INVALID")
        row = _coord(program, index, ROOT_VALUE_AXIS)
        values[name] = ROOT_ENUMS_BY_CODE[name].get(row.value_code) if name in ROOT_ENUMS_BY_CODE else row.scalar_value
    if set(values) != set(FIXED_ROOT): raise ValueError("ROOT_GENERATION_NOT_FIXED")
    for name, expected in FIXED_ROOT.items():
        actual=values[name]
        if isinstance(expected,float):
            if abs(float(actual)-expected)>1e-6: raise ValueError("ROOT_GENERATION_NOT_FIXED")
        elif actual!=expected: raise ValueError("ROOT_GENERATION_NOT_FIXED")
    return dict(FIXED_ROOT), digest(FIXED_ROOT)


@dataclass(frozen=True)
class Record:
    unit_id: str; tier: str; kind: str; key: str; polarity: int; authority: float
    session: int; inputs: tuple[str, ...] = (); outcome: str = ""; operator: str = ""


def compose(program: MumbraneProgram, session: int) -> tuple[list[Record], str, str, dict[str, str]]:
    root, root_hash = compile_root(program); atoms = {i:u.unit_id.removeprefix("atom:") for i,u in enumerate(program.units) if u.semantic_code == ATOM}
    identities = [u.unit_id.removeprefix("identity:") for u in program.units if u.semantic_code == IDENTITY]
    modes = ["brief" if u.semantic_code == CONVERSATION_BRIEF else "evidence" for u in program.units if u.semantic_code in {CONVERSATION_BRIEF, CONVERSATION_EVIDENCE}]
    if len(identities) > 1 or len(modes) != 1: raise ValueError("PRIMARY_PROFILE_INVALID")
    corrected = set()
    for index, unit in enumerate(program.units):
        if unit.semantic_code != CORRECTION: continue
        if unit.flags & TIER_MASK != SECONDARY: raise ValueError("CORRECTION_TIER_INVALID")
        if int(_coord(program,index,SESSION_AXIS).value_code) != session: continue
        selected = program.ports[unit.port_start:unit.port_start+unit.port_count]
        if len(selected) != 1: raise ValueError("CORRECTION_PORT_INVALID")
        corrected.add(program.units[selected[0].target_unit_index].unit_id)
    records=[]
    for index, unit in enumerate(program.units):
        if unit.semantic_code not in {FACT, RULE_ALL, RULE_ANY}: continue
        tier_code = unit.flags & TIER_MASK; tier = TIER_NAMES.get(tier_code)
        if tier is None: raise ValueError("TIER_INVALID")
        if _coord(program,index,PROVENANCE_AXIS).value_code != 1: raise ValueError("PROVENANCE_INVALID")
        unit_session = int(_coord(program,index,SESSION_AXIS).value_code)
        if tier == "secondary" and unit_session != session: continue
        if tier != "secondary" and unit_session != 0: raise ValueError("SCOPE_INVALID")
        if unit.unit_id in corrected: continue
        selected=program.ports[unit.port_start:unit.port_start+unit.port_count]
        polarity=1 if _coord(program,index,POLARITY_AXIS).value_code==1 else -1
        authority=float(_coord(program,index,AUTHORITY_AXIS).scalar_value)
        if unit.semantic_code == FACT:
            outcomes=[atoms.get(p.target_unit_index) for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            if len(outcomes)!=1 or outcomes[0] is None: raise ValueError("FACT_PORT_INVALID")
            records.append(Record(unit.unit_id,tier,"fact",outcomes[0],polarity,authority,unit_session))
        else:
            inputs=tuple(atoms[p.target_unit_index] for p in selected if p.role_code==ROLE_CODES["premise"] and p.target_unit_index in atoms)
            outcomes=[atoms.get(p.target_unit_index) for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            if not inputs or len(outcomes)!=1 or outcomes[0] is None: raise ValueError("RULE_PORT_INVALID")
            records.append(Record(unit.unit_id,tier,"rule","",polarity,authority,unit_session,inputs,outcomes[0],"if_any_then" if unit.semantic_code==RULE_ANY else "if_all_then"))
    meta={"identity":identities[0] if identities else "Parasite F2","response_mode":modes[0]}
    return records, root_hash, digest(tuple(sorted((r.unit_id,r.tier,r.kind,r.key,r.polarity,r.authority,r.inputs,r.outcome,r.operator) for r in records))), meta


def _solve(records: list[Record], target: str, root: dict[str, Any]) -> dict[str, Any]:
    keys={r.key for r in records if r.kind=="fact"}|{r.outcome for r in records if r.kind=="rule"}
    for r in records:
        keys.update(r.inputs)
    if target not in keys:
        return {"disposition":"unknown","selected":None,"reason":"TARGET_UNSUPPORTED","states":(),"trace":(),"support":(),"opposition":(),"tension":0.0}
    states={(key,pol):0.0 for key in keys for pol in (-1,1)}; sources={key:set() for key in states}; trace=[]
    for row in records:
        if row.kind!="fact": continue
        score=row.authority*root[f"{row.tier}_weight"]*root["source_multiplier"]
        state=(row.key,row.polarity)
        if score>=states[state]: states[state]=score; sources[state].add(row.unit_id)
    for depth in range(int(root["maximum_sweeps"])):
        nxt=dict(states); nxt_sources={key:set(value) for key,value in sources.items()}
        for row in records:
            if row.kind!="rule": continue
            values=[states[(key,1)] for key in row.inputs]
            base=max(values) if row.operator=="if_any_then" else min(values)
            score=min(1.0,base*row.authority*root[f"{row.tier}_weight"]*(root["path_decay"]**depth))
            outcome=(row.outcome,row.polarity)
            if score>nxt[outcome]:
                nxt[outcome]=score; nxt_sources[outcome]={row.unit_id}|set().union(*(sources[(key,1)] for key in row.inputs))
        delta=max((abs(nxt[k]-states[k]) for k in states),default=0.0); states,sources=nxt,nxt_sources
        trace.append(digest((depth,tuple(sorted(states.items())))))
        if delta<1e-12: break
    pos,neg=states[(target,1)],states[(target,-1)]; threshold=root["candidate_threshold"]; margin=root["alternative_margin"]
    if max(pos,neg)<threshold: disposition,selected,reason="unknown",None,"INSUFFICIENT_SUPPORT"
    elif pos>=threshold and neg>=threshold and abs(pos-neg)<=margin: disposition,selected,reason="alternatives",None,"CONFLICT_WITHIN_MARGIN"
    elif abs(pos-neg)>margin: disposition,selected,reason="candidate",1 if pos>neg else -1,"VERIFIED"
    else: disposition,selected,reason="unknown",None,"INSUFFICIENT_MARGIN"
    chosen=selected or (1 if pos>=neg else -1)
    return {"disposition":disposition,"selected":selected,"reason":reason,"states":tuple((k,states[(k,1)],states[(k,-1)]) for k in sorted(keys)),
            "trace":tuple(trace),"support":tuple(sorted(sources[(target,chosen)])),"opposition":tuple(sorted(sources[(target,-chosen)])),"tension":min(pos,neg)}


def execute(program: MumbraneProgram, query: dict[str, Any]) -> dict[str, Any]:
    if query.get("tenant_id")!="t" or query.get("reality_id")!="r": raise ValueError("REALITY_OR_TENANT_ISOLATION")
    session=int(query.get("session",0)); records,root_hash,field_hash,meta=compose(program,session)
    result=_solve(records,str(query["target"]),FIXED_ROOT)
    tier_hashes={name:digest(tuple(sorted(u.semantic_sha256 for u in program.units if u.flags&TIER_MASK==code)))
                 for code,name in TIER_NAMES.items()}
    contributors=tuple(sorted(set(result["support"])|set(result["opposition"])))
    labels={r.unit_id:r.tier for r in records}
    response={"identity":meta["identity"],"response_mode":meta["response_mode"],"disposition":result["disposition"],
        "selected":result["selected"],"reason":result["reason"],"states":result["states"],"trace":result["trace"],
        "support":result["support"],"opposition":result["opposition"],"tension":result["tension"],
        "contributors":tuple((uid,labels[uid]) for uid in contributors),"root_hash":root_hash,"tier_hashes":tier_hashes,
        "field_hash_before":field_hash,"field_hash_after":field_hash,"substrate_hash":program.substrate_sha256,
        "session":session,"query_id":str(query["query_id"])}
    return {**response,"certificate_hash":digest(response)}
