"""Evaluator-owned parser and fixed-point implementation; never imports runtime."""

from __future__ import annotations

from ltm_r2.codebook import AXIS_CODES, CLASS_CODES, ROLE_CODES

from .codebook import CLAMP, ENUMS_BY_CODE, GENERAL, OPERATOR_BY_CODE, REQUIRED_ROOT, ROOT, ROOT_BY_CODE, ROOT_VALUE_AXIS, TIER_MASK


def _coord(program,index,axis):
    rows=[row for row in program.coordinates if row.unit_index==index and row.axis_code==axis]
    if len(rows)!=1: raise ValueError("ROOT_VALUE_INVALID")
    return rows[0]


def evaluate(program, query):
    root={}; root_ids=[]
    for index,unit in enumerate(program.units):
        if unit.flags&TIER_MASK!=ROOT: continue
        if unit.port_count: raise ValueError("ROOT_FACTUAL_OPERATION_FORBIDDEN")
        name=ROOT_BY_CODE.get(unit.semantic_code)
        if name is None or name in root: raise ValueError("ROOT_OPCODE_INVALID")
        row=_coord(program,index,ROOT_VALUE_AXIS); root[name]=ENUMS_BY_CODE[name].get(row.value_code) if name in ENUMS_BY_CODE else row.scalar_value
        root_ids.append((unit.unit_id,unit.semantic_sha256))
    if REQUIRED_ROOT-set(root): raise ValueError("ROOT_SET_REQUIRED")
    active={"if_all_then","if_any_then"} if root["active_operators"]=="both" else {root["active_operators"]}
    states={}; clamps=[]; factors=[]
    for index,unit in enumerate(program.units):
        if unit.flags&TIER_MASK==ROOT: continue
        if unit.unit_class_code==CLASS_CODES["content"]:
            states[unit.unit_id]=[0.0,0.0]
            if unit.flags&CLAMP: clamps.append((unit.unit_id,1 if _coord(program,index,AXIS_CODES["polarity"]).value_code==1 else -1))
        elif unit.unit_class_code==CLASS_CODES["operator"] and OPERATOR_BY_CODE.get(unit.semantic_code) in active:
            selected=program.ports[unit.port_start:unit.port_start+unit.port_count]
            inputs=[program.units[p.target_unit_index].unit_id for p in selected if p.role_code==ROLE_CODES["premise"]]
            outcomes=[program.units[p.target_unit_index].unit_id for p in selected if p.role_code==ROLE_CODES["conclusion"]]
            polarity=1 if _coord(program,index,AXIS_CODES["polarity"]).value_code==1 else -1
            factors.append((unit.unit_id,OPERATOR_BY_CODE[unit.semantic_code],inputs,outcomes[0],polarity,unit.base_weight))
    for atom,polarity in clamps: states[atom][0 if polarity>0 else 1]=1.0
    factor_states={item[0]:0.0 for item in factors}; residual=float("inf")
    def objective(candidate_states,candidate_factors):
        value=sum((item-1.0)**2 for item in candidate_factors.values())
        value+=sum((channels[0]-1.0)**2 for channels in candidate_states.values() if channels[0]>0)
        value+=sum(channels[1]**2 for channels in candidate_states.values())
        value+=sum((candidate_states[atom][0]-1.0)**2 for atom,polarity in clamps if polarity>0)
        return value-2.0*sum(sum(channels) for channels in candidate_states.values())
    prior=float("inf")
    for iteration in range(int(root["maximum_sweeps"])):
        targets={}; next_states={key:list(value) for key,value in states.items()}
        for factor_id,operator,inputs,outcome,polarity,weight in factors:
            values=[states[item][0] for item in inputs]
            base=max(values) if operator=="if_any_then" or root["conjunction_mode"]=="quorum" else min(values)
            target=max(0.0,min(1.0,base*weight*float(root["source_multiplier"])*(float(root["path_decay"])**iteration)))
            targets[factor_id]=target; channel=0 if polarity>0 else 1; next_states[outcome][channel]=max(next_states[outcome][channel],target)
        new_objective=objective(next_states,targets); old_objective=objective(states,factor_states)
        if new_objective>old_objective+1e-10: break
        residual=max([abs(next_states[a][c]-states[a][c]) for a in states for c in (0,1)]+[abs(targets[k]-factor_states[k]) for k in factor_states]+[0.0])
        states,factor_states=next_states,targets
        if residual<=1e-10 and abs(prior-new_objective)<=1e-10: break
        prior=new_objective
    pos,neg=states[str(query["target"])]
    if residual>1e-10 and iteration+1>=int(root["maximum_sweeps"]): disposition="incomplete_equilibrium"
    elif max(pos,neg)<float(root["candidate_threshold"]): disposition="unknown"
    elif pos>=float(root["candidate_threshold"]) and neg>=float(root["candidate_threshold"]) and abs(pos-neg)<=float(root["alternative_margin"]): disposition="alternatives"
    elif pos-neg>float(root["alternative_margin"]): disposition="candidate"
    else: disposition="unknown"
    return {"disposition":disposition,"activation":pos,"opposition":neg,"atom_states":tuple((key,*states[key]) for key in sorted(states)),
            "factor_states":tuple(sorted(factor_states.items())),"residual":residual}
