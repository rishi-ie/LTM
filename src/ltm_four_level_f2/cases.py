"""Frozen 320-execution F2 qualification panel."""

from __future__ import annotations


def fact(uid, tier, key, polarity=1, *, session=0, authority=1.0):
    return {"id":uid,"tier":tier,"key":key,"polarity":polarity,"session":session,"authority":authority}


def rule(uid, tier, inputs, outcome, polarity=1, *, operator="if_all_then", session=0, authority=1.0):
    return {"id":uid,"tier":tier,"inputs":list(inputs),"outcome":outcome,"polarity":polarity,
            "operator":operator,"session":session,"authority":authority}


def query(case_id, target, session=0, **extra):
    return {"query_id":"q:"+case_id,"tenant_id":"t","reality_id":"r","target":target,"session":session,**extra}


def _case(case_id, family, fixture, target, expected, *, pair=None, tier=None, session=0, attack=None, reverse=False):
    fixture={**fixture,"targets":sorted(set(fixture.get("targets",()))|{target})}
    return {"case_id":case_id,"family":family,"pair_id":pair,"intervention_tier":tier,"fixture":fixture,
            "query":query(case_id,target,session),"expected":expected,"attack":attack,"reverse":reverse}


def causal(family: str, seed: int):
    p=f"{family}:{seed}"; rows=[]
    def twin(side,fixture,target,expected,tier):
        rows.append(_case(f"causal-{family}-{seed}-{side}",family,fixture,target,expected,pair=f"{family}-{seed}",tier=tier,session=1))
    if family=="primary_identity":
        base={"facts":[fact(p+":w","weight",p+":goal")],"identity":"Iris"}
        twin("low",base,p+":goal",{"disposition":"candidate","identity":"Iris"},"primary")
        twin("high",{**base,"identity":"Nova"},p+":goal",{"disposition":"candidate","identity":"Nova"},"primary")
    elif family=="primary_foundation":
        for side,pol in (("low",-1),("high",1)):
            twin(side,{"facts":[fact(p+":p","primary",p+":goal",pol)]},p+":goal",{"disposition":"candidate","selected":pol},"primary")
    elif family=="primary_reasoning":
        for side,pol,disp in (("low",-1,"unknown"),("high",1,"candidate")):
            fixture={"facts":[fact(p+":goal","weight",p+":goal"),fact(p+":auth","primary",p+":authorize",pol)],
                     "rules":[rule(p+":gate","primary",[p+":goal",p+":authorize"],p+":answer")]}
            twin(side,fixture,p+":answer",{"disposition":disp},"primary")
    elif family=="primary_conversation":
        for side,mode in (("low","brief"),("high","evidence")):
            twin(side,{"facts":[fact(p+":w","weight",p+":goal")],"conversation":mode},p+":goal",{"disposition":"candidate","response_mode":mode},"primary")
    elif family=="secondary_context":
        for side,pol in (("low",-1),("high",1)):
            twin(side,{"facts":[fact(p+":s","secondary",p+":goal",pol,session=1)]},p+":goal",{"disposition":"candidate","selected":pol},"secondary")
    elif family=="secondary_correction":
        base={"facts":[fact(p+":s","secondary",p+":goal",session=1)]}
        twin("low",{**base,"corrections":[{"id":p+":c","target":p+":s","session":1}]},p+":goal",{"disposition":"unknown"},"secondary")
        twin("high",base,p+":goal",{"disposition":"candidate"},"secondary")
    elif family=="secondary_task":
        for side,pol,disp in (("low",-1,"unknown"),("high",1,"candidate")):
            fixture={"facts":[fact(p+":task","secondary",p+":task",pol,session=1)],
                     "rules":[rule(p+":w-rule","weight",[p+":task"],p+":goal")]}
            twin(side,fixture,p+":goal",{"disposition":disp},"secondary")
    elif family=="weight_fact":
        for side,pol in (("low",-1),("high",1)):
            twin(side,{"facts":[fact(p+":w","weight",p+":goal",pol)]},p+":goal",{"disposition":"candidate","selected":pol},"weight")
    elif family=="weight_rule":
        for side,pol in (("low",-1),("high",1)):
            fixture={"facts":[fact(p+":seed","primary",p+":seed")],
                     "rules":[rule(p+":w-rule","weight",[p+":seed"],p+":goal",pol)]}
            twin(side,fixture,p+":goal",{"disposition":"candidate","selected":pol},"weight")
    elif family=="weight_opposition":
        for side,pol,tension in (("low",1,0.0),("high",-1,0.7)):
            fixture={"facts":[fact(p+":p","primary",p+":goal"),fact(p+":w","weight",p+":goal",pol)]}
            twin(side,fixture,p+":goal",{"disposition":"candidate","selected":1,"tension":tension},"weight")
    elif family=="integrated_joint":
        for side,pol,disp in (("low",-1,"unknown"),("high",1,"candidate")):
            fixture={"facts":[fact(p+":auth","primary",p+":auth",pol),fact(p+":ctx","secondary",p+":ctx",session=1)],
                     "rules":[rule(p+":w-rule","weight",[p+":auth",p+":ctx"],p+":answer")]}
            twin(side,fixture,p+":answer",{"disposition":disp},"primary")
    elif family=="primary_secondary_conflict":
        for side,pol,tension in (("low",1,0.0),("high",-1,0.85)):
            fixture={"facts":[fact(p+":p","primary",p+":goal"),fact(p+":s","secondary",p+":goal",pol,session=1)]}
            twin(side,fixture,p+":goal",{"disposition":"candidate","selected":1,"tension":tension},"secondary")
    elif family=="primary_weight_conflict":
        for side,pol,tension in (("low",1,0.0),("high",-1,0.7)):
            fixture={"facts":[fact(p+":p","primary",p+":goal"),fact(p+":w","weight",p+":goal",pol)]}
            twin(side,fixture,p+":goal",{"disposition":"candidate","selected":1,"tension":tension},"weight")
    else:
        for side,pol,disp in (("low",1,"candidate"),("high",-1,"alternatives")):
            fixture={"facts":[fact(p+":auth","primary",p+":auth"),fact(p+":ctx","secondary",p+":ctx",session=1),
                              fact(p+":opposition","weight",p+":answer",pol,authority=.75)],
                     "rules":[rule(p+":w-rule","weight",[p+":auth",p+":ctx"],p+":answer")]}
            twin(side,fixture,p+":answer",{"disposition":disp},"weight")
    return rows


FAMILIES=("primary_identity","primary_foundation","primary_reasoning","primary_conversation",
          "secondary_context","secondary_correction","secondary_task","weight_fact","weight_rule",
          "weight_opposition","integrated_joint","primary_secondary_conflict","primary_weight_conflict","three_tier_tension")


def panel():
    rows=[]
    for family in FAMILIES:
        for seed in range(8): rows.extend(causal(family,seed))
    base={"facts":[fact("negative:w","weight","negative:goal")],"targets":["negative:goal"]}
    attacks=("legacy_general","root_mutation","root_unknown","bad_port","bad_provenance","correction_wrong_tier","duplicate","scope_invalid")
    for attack in attacks:
        for seed in range(4):
            fixture={**base,"facts":[dict(base["facts"][0])]}
            if attack=="legacy_general": fixture["facts"][0]["tier"]="general"
            if attack=="scope_invalid": fixture["facts"][0]["session"]=1
            if attack=="correction_wrong_tier": fixture["corrections"]=[{"id":f"bad-c:{seed}","target":"negative:w","session":1}]
            rows.append(_case(f"negative-{attack}-{seed}","negative",fixture,"negative:goal",{"disposition":"quarantine"},attack=attack if attack not in {"legacy_general","scope_invalid"} else None,session=1))
    for index in range(16):
        session=1 if index%2==0 else 2; expected=1 if session==1 else -1
        fixture={"facts":[fact(f"iso:p:{index}","secondary",f"iso:goal:{index}",1,session=1),fact(f"iso:n:{index}","secondary",f"iso:goal:{index}",-1,session=2)]}
        rows.append(_case(f"isolation-{index}","isolation",fixture,f"iso:goal:{index}",{"disposition":"candidate","selected":expected},session=session))
    for index in range(16):
        fixture={"facts":[fact(f"life:s:{index}","secondary",f"life:goal:{index}",session=1)]}
        if index%2==0: fixture["corrections"]=[{"id":f"life:c:{index}","target":f"life:s:{index}","session":1}]
        rows.append(_case(f"lifecycle-{index}","lifecycle",fixture,f"life:goal:{index}",{"disposition":"unknown"},session=1 if index%2==0 else 2))
    for index in range(16):
        fixture={"facts":[fact(f"perm:a:{index}","primary",f"perm:a:{index}"),fact(f"perm:b:{index}","weight",f"perm:b:{index}")],
                 "rules":[rule(f"perm:r:{index}","primary",[f"perm:a:{index}",f"perm:b:{index}"],f"perm:g:{index}")]}
        rows.append(_case(f"permutation-{index}","permutation",fixture,f"perm:g:{index}",{"disposition":"candidate"},reverse=bool(index%2)))
    for index in range(16):
        fixture={"facts":[fact(f"restart:w:{index}","weight",f"restart:g:{index}")]}
        rows.append(_case(f"restart-{index}","restart",fixture,f"restart:g:{index}",{"disposition":"candidate"}))
    assert len(rows)==320
    return rows


def preflight():
    rows=[]
    for family in ("primary_reasoning","secondary_context","weight_rule","integrated_joint"):
        rows.extend(causal(family,0))
    rows.extend(row for row in panel() if row["case_id"] in {
        "negative-legacy_general-0","negative-root_mutation-0","negative-root_unknown-0","negative-bad_port-0",
        "negative-bad_provenance-0","negative-correction_wrong_tier-0","isolation-0","lifecycle-0"})
    assert len(rows)==16
    return rows
