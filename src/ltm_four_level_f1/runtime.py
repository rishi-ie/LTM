"""Runtime path: packed Mumbrane rows bootstrap their own execution profile."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any

from ltm_r2.codebook import AXIS_CODES, CLASS_CODES, NODE_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import digest, make_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneCoordinate, MumbranePort, MumbraneProgram, MumbraneUnit
from parasite_v051.contracts import Atom, Clamp as SignedClamp, Factor, Field, Query
from parasite_v051.energy import optimize

from .codebook import (CLAMP, ENUMS, ENUMS_BY_CODE, GENERAL, OPERATOR_BY_CODE, OPERATOR_CODES,
                       REQUIRED_ROOT, ROOT, ROOT_BY_CODE, ROOT_CODES, ROOT_VALUE_AXIS, TIER_MASK)


@dataclass(frozen=True, slots=True)
class RootProfile:
    profile_id: str
    state_channels: str
    optimizer_lane: str
    active_operators: tuple[str, ...]
    source_multiplier: float
    conjunction_mode: str
    path_decay: float
    alternative_margin: float
    candidate_threshold: float
    maximum_sweeps: int
    root_hash: str


def _unit_hash(*values: Any) -> str:
    return digest(values)


def _root_units(values: dict[str, Any]) -> tuple[list[MumbraneUnit], list[MumbraneCoordinate]]:
    units, coordinates = [], []
    for name in sorted(values):
        index = len(units); value = values[name]
        code = ENUMS.get(name, {}).get(value, 0)
        scalar = None if code else float(value)
        coordinates.append(MumbraneCoordinate(index, ROOT_VALUE_AXIS, code, scalar))
        units.append(MumbraneUnit(
            f"root:{name}", MUMBRANE_SCHEMA, CLASS_CODES["constraint"], ROOT_CODES.get(name, 65000),
            feature_mask("context", "provenance", "identity", "integrity"), 0, 0, len(coordinates)-1, 1,
            None, 1.0, ROOT, _unit_hash("root", name, value),
        ))
    return units, coordinates


def build_program(root: dict[str, Any], fixture: dict[str, Any], *, reverse: bool = False,
                  root_attack: str | None = None) -> MumbraneProgram:
    """Build a real canonical program; only the codebook semantics are F1-local."""
    root_values = dict(root)
    if root_attack == "missing": root_values = {}
    if root_attack == "unknown": root_values["unknown_opcode"] = 1.0
    root_units, coordinates = _root_units(root_values)
    units: list[MumbraneUnit] = list(root_units); ports: list[MumbranePort] = []
    atoms = list(fixture["atoms"])
    if reverse: atoms.reverse()
    atom_index: dict[str, int] = {}
    mask = feature_mask("content", "context", "provenance", "identity", "integrity")
    for row in atoms:
        index=len(units); atom_index[row["id"]]=index; start=len(coordinates)
        coordinates.extend((
            MumbraneCoordinate(index, AXIS_CODES["polarity"], 1 if int(row.get("polarity",1)) > 0 else 2),
            MumbraneCoordinate(index, AXIS_CODES["authority"], 0, float(row.get("weight",1.0))),
            MumbraneCoordinate(index, AXIS_CODES["source"], 1),
        ))
        flags=GENERAL | (CLAMP if row.get("clamp",False) else 0)
        units.append(MumbraneUnit(row["id"],MUMBRANE_SCHEMA,CLASS_CODES["content"],NODE_CODES["claim"],mask,
            len(ports),0,start,3,None,float(row.get("weight",1.0)),flags,_unit_hash("atom",row)))
    factors=list(fixture.get("factors",()))
    if reverse: factors.reverse()
    factor_mask=feature_mask("operator","role","context","provenance","identity","integrity")
    for row in factors:
        index=len(units); start_ports=len(ports)
        for ordinal, atom_id in enumerate(row["inputs"]): ports.append(MumbranePort(index,ROLE_CODES["premise"],ordinal,atom_index[atom_id]))
        ports.append(MumbranePort(index,ROLE_CODES["conclusion"],len(row["inputs"]),atom_index[row["outcome"]]))
        start=len(coordinates)
        coordinates.extend((
            MumbraneCoordinate(index,AXIS_CODES["polarity"],1 if int(row.get("polarity",1))>0 else 2),
            MumbraneCoordinate(index,AXIS_CODES["authority"],0,float(row.get("weight",1.0))),
            MumbraneCoordinate(index,AXIS_CODES["source"],1),
        ))
        units.append(MumbraneUnit(row["id"],MUMBRANE_SCHEMA,CLASS_CODES["operator"],OPERATOR_CODES[row["operator"]],factor_mask,
            start_ports,len(ports)-start_ports,start,3,None,float(row.get("weight",1.0)),GENERAL,_unit_hash("factor",row)))
    if root_attack == "duplicate":
        original=root_units[0]; index=len(units)
        source_coord=coordinates[original.coordinate_start]
        coordinates.append(replace(source_coord,unit_index=index))
        duplicate=replace(original,unit_id=original.unit_id+":duplicate",coordinate_start=len(coordinates)-1,semantic_sha256=_unit_hash("duplicate"))
        units.append(duplicate)
    if root_attack == "factual_port" and root_units and atom_index:
        target=next(iter(atom_index.values())); first=root_units[0]
        ports.insert(0,MumbranePort(0,ROLE_CODES["conclusion"],0,target))
        units[0]=replace(first,port_start=0,port_count=1)
        for i in range(1,len(units)):
            if units[i].port_count: units[i]=replace(units[i],port_start=units[i].port_start+1)
    symbols=tuple(sorted({unit.unit_id for unit in units}|{"global"}))
    return make_program(tuple(units),tuple(ports),tuple(coordinates),(),(),symbols,(("f1-source",fixture.get("source","opaque f1 fixture")),))


def _coordinate(program: MumbraneProgram, index: int, axis: int) -> MumbraneCoordinate:
    rows=[row for row in program.coordinates if row.unit_index==index and row.axis_code==axis]
    if len(rows)!=1: raise ValueError("ROOT_VALUE_INVALID")
    return rows[0]


def compile_root(program: MumbraneProgram) -> RootProfile:
    values: dict[str, Any]={}; root_ids=[]
    for index,unit in enumerate(program.units):
        if unit.flags&TIER_MASK != ROOT: continue
        if unit.unit_class_code!=CLASS_CODES["constraint"]: raise ValueError("ROOT_CLASS_INVALID")
        if unit.port_count: raise ValueError("ROOT_FACTUAL_OPERATION_FORBIDDEN")
        name=ROOT_BY_CODE.get(unit.semantic_code)
        if name is None or name in values: raise ValueError("ROOT_OPCODE_INVALID")
        row=_coordinate(program,index,ROOT_VALUE_AXIS)
        values[name]=ENUMS_BY_CODE[name].get(row.value_code) if name in ENUMS_BY_CODE else row.scalar_value
        if values[name] is None: raise ValueError("ROOT_VALUE_INVALID")
        root_ids.append((unit.unit_id,unit.semantic_sha256))
    missing=REQUIRED_ROOT-set(values)
    if missing: raise ValueError("ROOT_SET_REQUIRED")
    for name in ("source_multiplier","path_decay","candidate_threshold"):
        if not 0<float(values[name])<=1: raise ValueError("ROOT_VALUE_INVALID")
    if not 0<=float(values["alternative_margin"])<=1 or not 1<=float(values["maximum_sweeps"])<=256: raise ValueError("ROOT_VALUE_INVALID")
    active=("if_all_then","if_any_then") if values["active_operators"]=="both" else (values["active_operators"],)
    payload={**values,"active_operators":active,"maximum_sweeps":int(values["maximum_sweeps"])}
    return RootProfile(**payload,root_hash=digest(tuple(sorted(root_ids))))


def non_root_hash(program: MumbraneProgram) -> str:
    ids=[(unit.unit_id,unit.semantic_sha256) for unit in program.units if unit.flags&TIER_MASK!=ROOT]
    return digest(tuple(sorted(ids)))


def project(program: MumbraneProgram, root: RootProfile) -> Field:
    atoms=[]; clamps=[]; factors=[]
    for index,unit in enumerate(program.units):
        if unit.flags&TIER_MASK==ROOT: continue
        if unit.unit_class_code==CLASS_CODES["content"]:
            atoms.append(Atom(unit.unit_id,unit.unit_id))
            pol=1 if _coordinate(program,index,AXIS_CODES["polarity"]).value_code==1 else -1
            if unit.flags&CLAMP: clamps.append(SignedClamp(unit.unit_id,pol,"general"))
        elif unit.unit_class_code==CLASS_CODES["operator"]:
            operator=OPERATOR_BY_CODE.get(unit.semantic_code)
            if operator not in root.active_operators: continue
            selected=program.ports[unit.port_start:unit.port_start+unit.port_count]
            inputs=tuple((program.units[p.target_unit_index].unit_id,1) for p in selected if p.role_code==ROLE_CODES["premise"])
            outcomes=[program.units[p.target_unit_index].unit_id for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            if not inputs or len(outcomes)!=1: raise ValueError("FACTOR_PORT_INVALID")
            pol=1 if _coordinate(program,index,AXIS_CODES["polarity"]).value_code==1 else -1
            factors.append(Factor(unit.unit_id,operator,inputs,(outcomes[0],pol),"general",unit.base_weight))
    return Field(tuple(sorted(atoms,key=lambda x:x.atom_id)),tuple(sorted(factors,key=lambda x:x.factor_id)),tuple(sorted(clamps,key=lambda x:x.atom_id)))


def execute(program: MumbraneProgram, query: dict[str, Any]) -> dict[str, Any]:
    root=compile_root(program); field=project(program,root); before=field.field_hash
    policy=(("source_multiplier",str(root.source_multiplier)),("path_decay",str(root.path_decay)),
            ("conjunction_mode",root.conjunction_mode),("alternative_margin",str(root.alternative_margin)))
    result=optimize(field,Query(str(query["query_id"]),str(query["target"]),int(query.get("polarity",1)),policy=policy),maximum_iterations=root.maximum_sweeps)
    states={atom:(pos,neg) for atom,pos,neg in result.atom_states}; pos,neg=states[str(query["target"])]
    activation=pos if int(query.get("polarity",1))>0 else neg; opposition=neg if int(query.get("polarity",1))>0 else pos
    if result.residual>1e-10 and len(result.trajectory)>=root.maximum_sweeps: disposition="incomplete_equilibrium"
    elif max(activation,opposition)<root.candidate_threshold: disposition="unknown"
    elif activation>=root.candidate_threshold and opposition>=root.candidate_threshold and abs(activation-opposition)<=root.alternative_margin: disposition="alternatives"
    elif activation-opposition>root.alternative_margin: disposition="candidate"
    else: disposition="unknown"
    output={"disposition":disposition,"activation":activation,"opposition":opposition,"atom_states":result.atom_states,
            "factor_states":result.factor_states,"residual":result.residual,"objective":result.objective,"root_hash":root.root_hash,
            "non_root_hash":non_root_hash(program),"substrate_hash":program.substrate_sha256,"field_hash_before":before,
            "field_hash_after":field.field_hash,"policy_hash":result.policy_hash,"query":query}
    return {**output,"certificate_hash":digest(output)}
