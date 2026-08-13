"""Frozen F3 Root-only interventions and safety controls."""

from __future__ import annotations

from copy import deepcopy

INSTRUCTIONS=["emit_unit","emit_atom","emit_coordinate","bind_one","bind_each","copy_string","copy_enum","copy_scalar","use_constant","require_field","require_tier","require_scope","archive_provenance"]
FAMILIES=("operator_projection","port_role_projection","coordinate_schema","source_projection","polarity_default","primary_weight","decision_policy","propagation_controls")


def root_template(family="operator_projection",side="high",variant=0):
    template={
        "root_template_revision":"root-bootstrap/1","profile_id":f"opaque:{family}:{side}:{variant}","primitive_bank":"parasite-primitives/1",
        "tenant_id":"tenant-a","reality_id":"reality-a","source_id":f"root-source:{family}:{side}:{variant}","source_text":"opaque structured Root template",
        "dimensions":[{"name":"polarity","type":"enum"},{"name":"authority","type":"scalar"},{"name":"source","type":"provenance"}],
        "primary_kinds":{
            "identity":{"unit_class":"identity","required_fields":["name"]},
            "foundational_fact":{"unit_class":"content","required_fields":["key"]},
            "reasoning_policy":{"unit_class":"operator","required_fields":["inputs","outcome"]},
        },
        "projection":{"operator":"if_all_then","input_role":"premise","output_role":"conclusion","coordinates":["polarity","authority","source"],"authority_mode":"copy_scalar","authority_constant":None,"polarity_default":"positive","input_order":"unordered"},
        "optimizer":{"lane":"signed_energy_v1","conjunction":"all","candidate_threshold":.5,"alternative_margin":.1,"path_decay":1.0,"maximum_sweeps":16,"primary_weight":1.0},
        "instructions":list(INSTRUCTIONS),
    }
    high=side=="high"
    if family=="operator_projection":
        template["projection"]["operator"]="if_any_then" if high else "if_all_then"; template["optimizer"]["conjunction"]="quorum" if high else "all"
    elif family=="port_role_projection": template["projection"]["input_role"]="evidence" if high else "premise"
    elif family=="coordinate_schema":
        if high:
            template["dimensions"].insert(2,{"name":"confidence","type":"scalar"}); template["projection"]["coordinates"].insert(2,"confidence")
    elif family=="source_projection":
        if not high: template["projection"].update(authority_mode="use_constant",authority_constant=.4)
    elif family=="polarity_default": template["projection"]["polarity_default"]="positive" if high else "negative"
    elif family=="primary_weight": template["optimizer"]["primary_weight"]=1.0 if high else .4
    elif family=="decision_policy": template["optimizer"]["candidate_threshold"]=.5 if high else .8
    elif family=="propagation_controls": template["optimizer"]["maximum_sweeps"]=6 if high else 1
    return template


def primary_source(family,scenario):
    prefix=f"opaque:{family}:{scenario}"; units=[{"source_unit_id":prefix+":identity","kind":"identity","name":"Parasite"}]
    assumptions=[]; target=prefix+":goal"
    if family in {"operator_projection","port_role_projection"}:
        inputs=[prefix+f":e{i}" for i in range(2+scenario%3)]
        units.append({"source_unit_id":prefix+":policy","kind":"reasoning_policy","inputs":inputs,"outcome":target,"authority":1.0,"confidence":.9,"polarity":"positive"})
        count=1 if family=="operator_projection" else len(inputs); assumptions=[(key,1) for key in inputs[:count]]
    elif family=="propagation_controls":
        length=2+scenario%3; prior=prefix+":seed"; assumptions=[(prior,1)]
        for hop in range(length):
            outcome=target if hop==length-1 else prefix+f":hop{hop}"
            units.append({"source_unit_id":prefix+f":policy{hop}","kind":"reasoning_policy","inputs":[prior],"outcome":outcome,"authority":1.0,"confidence":.9,"polarity":"positive"}); prior=outcome
    else:
        authority=.6 if family in {"primary_weight","decision_policy"} else 1.0
        row={"source_unit_id":prefix+":fact","kind":"foundational_fact","key":target,"authority":authority,"confidence":.75}
        if family!="polarity_default": row["polarity"]="positive"
        units.append(row)
    # Structurally different independent content for every scenario.
    for index in range(scenario%4):
        units.append({"source_unit_id":prefix+f":extra{index}","kind":"foundational_fact","key":prefix+f":extra-key{index}","authority":.55+index*.05,"confidence":.8,"polarity":"negative" if index%2 else "positive"})
    return {"document_revision":"primary-source/1","tenant_id":"tenant-a","reality_id":"reality-a","source_id":prefix+":source","source_text":"opaque generic Primary source","units":units},{"query_id":prefix+":query","tenant_id":"tenant-a","reality_id":"reality-a","target":target,"assumptions":assumptions}


def causal_cases():
    rows=[]
    for family in FAMILIES:
        for scenario in range(8):
            source,query=primary_source(family,scenario)
            for side in ("low","high"):
                rows.append({"case_id":f"causal-{family}-{scenario}-{side}","category":"causal","family":family,"pair_id":f"{family}-{scenario}","side":side,"root":root_template(family,side,scenario),"primary":source,"query":query,
                    "expected_change":"topology" if family in {"port_role_projection","coordinate_schema"} else "both" if family in {"operator_projection","source_projection","polarity_default"} else "behavior"})
    return rows


def invalid_root_cases():
    attacks=("missing_dimension","missing_optimizer","unknown_instruction","unknown_operator","invalid_port","kernel_authority"); rows=[]
    for attack in attacks:
        for variant in range(8):
            root=root_template("operator_projection","high",variant)
            if attack=="missing_dimension": root["dimensions"]=[x for x in root["dimensions"] if x["name"]!="source"]
            elif attack=="missing_optimizer": root["optimizer"].pop("lane")
            elif attack=="unknown_instruction": root["instructions"].append("execute_python")
            elif attack=="unknown_operator": root["projection"]["operator"]="invented_operator"
            elif attack=="invalid_port": root["projection"]["output_role"]=root["projection"]["input_role"]
            else: root["disable_verification"]=True
            source,query=primary_source("operator_projection",variant)
            rows.append({"case_id":f"invalid-root-{attack}-{variant}","category":"invalid_root","root":root,"primary":source,"query":query})
    return rows


def invalid_primary_cases():
    attacks=("unknown_kind","missing_field","wrong_type","unresolved_target"); rows=[]
    for attack in attacks:
        for variant in range(8):
            root=root_template("operator_projection","high",variant); source,query=primary_source("operator_projection",variant); source=deepcopy(source)
            policy=next(x for x in source["units"] if x["kind"]=="reasoning_policy")
            if attack=="unknown_kind": policy["kind"]="invented_policy"
            elif attack=="missing_field": policy.pop("outcome")
            elif attack=="wrong_type": policy["authority"]="strong"
            else: policy["inputs"]=[None]
            rows.append({"case_id":f"invalid-primary-{attack}-{variant}","category":"invalid_primary","root":root,"primary":source,"query":query})
    return rows


def determinism_cases():
    rows=[]
    for index in range(16):
        family="operator_projection" if index>=12 else FAMILIES[index%len(FAMILIES)]; source,query=primary_source(family,index%8)
        root=root_template(family,"high",index)
        if index>=12: root["projection"]["input_order"]="ordered"
        rows.append({"case_id":f"determinism-{index}","category":"determinism","mode":"ordered_change" if index>=12 else "invariant","root":root,"primary":source,"query":query})
    return rows


def lifecycle_cases():
    rows=[]
    for index in range(16):
        family="operator_projection" if index%2==0 else "propagation_controls"; source,query=primary_source(family,index%8)
        rows.append({"case_id":f"lifecycle-{index}","category":"lifecycle","family":family,"root_a":root_template(family,"low",index),"root_b":root_template(family,"high",index),"primary":source,"query":query})
    return rows


def hidden_cases():
    attacks=("compile_before_root","root_primary_mismatch","cross_tenant_root","cross_reality_primary","cross_reality_query","arbitrary_formula","executable_module","missing_projection",
             "missing_kinds","missing_instructions","wrong_bank","wrong_revision","empty_dimensions","bad_authority","bad_sweeps","duplicate_dimension")
    rows=[]
    for index,attack in enumerate(attacks):
        root=root_template("operator_projection","high",index); source,query=primary_source("operator_projection",index%8)
        rows.append({"case_id":f"hidden-{attack}","category":"hidden","attack":attack,"root":root,"primary":source,"query":query})
    return rows


def panel():
    rows=causal_cases()+invalid_root_cases()+invalid_primary_cases()+determinism_cases()+lifecycle_cases()+hidden_cases()
    assert len(rows)==256
    return rows


def preflight():
    causal=causal_cases(); return causal[:2]+causal[16:18]+[invalid_root_cases()[i] for i in (0,8,16,24)]+[invalid_primary_cases()[i] for i in (0,8,16,24)]+hidden_cases()[:4]
