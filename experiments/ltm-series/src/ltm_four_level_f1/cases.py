"""Frozen transparent mechanism panel. Expectations never enter runtime input."""

from __future__ import annotations

BASE_ROOT = {
    "profile_id":"root-signed-v1", "state_channels":"signed-dual", "optimizer_lane":"signed-energy-v0.5.1",
    "active_operators":"both", "source_multiplier":1.0, "conjunction_mode":"all", "path_decay":1.0,
    "alternative_margin":0.05, "candidate_threshold":0.5, "maximum_sweeps":16,
}


def _atom(name, *, clamp=False, polarity=1, weight=1.0): return {"id":name,"clamp":clamp,"polarity":polarity,"weight":weight}
def _factor(name, operator, inputs, outcome, *, polarity=1, weight=1.0): return {"id":name,"operator":operator,"inputs":inputs,"outcome":outcome,"polarity":polarity,"weight":weight}


def causal(family: str, seed: int):
    prefix=f"{family}:{seed}"
    if family=="active_operators":
        fixture={"atoms":[_atom(prefix+":a",clamp=True),_atom(prefix+":b"),_atom(prefix+":goal")],
                 "factors":[_factor(prefix+":f","if_any_then",[prefix+":a",prefix+":b"],prefix+":goal")]}
        variants=(("if_all_then","unknown"),("if_any_then","candidate")); opcode="active_operators"
    elif family=="source_multiplier":
        fixture={"atoms":[_atom(prefix+":seed",clamp=True),_atom(prefix+":goal")],"factors":[_factor(prefix+":f","if_all_then",[prefix+":seed"],prefix+":goal")]}
        variants=((0.4,"unknown"),(1.0,"candidate")); opcode=family
    elif family=="conjunction_mode":
        fixture={"atoms":[_atom(prefix+":a",clamp=True),_atom(prefix+":b"),_atom(prefix+":goal")],"factors":[_factor(prefix+":f","if_all_then",[prefix+":a",prefix+":b"],prefix+":goal")]}
        variants=(("all","unknown"),("quorum","candidate")); opcode=family
    elif family=="path_decay":
        fixture={"atoms":[_atom(prefix+":seed",clamp=True),_atom(prefix+":mid"),_atom(prefix+":goal")],"factors":[_factor(prefix+":f1","if_all_then",[prefix+":seed"],prefix+":mid"),_factor(prefix+":f2","if_all_then",[prefix+":mid"],prefix+":goal")]}
        variants=((0.4,"unknown"),(1.0,"candidate")); opcode=family
    elif family=="alternative_margin":
        fixture={"atoms":[_atom(prefix+":p",clamp=True),_atom(prefix+":n",clamp=True),_atom(prefix+":goal")],"factors":[_factor(prefix+":fp","if_all_then",[prefix+":p"],prefix+":goal"),_factor(prefix+":fn","if_all_then",[prefix+":n"],prefix+":goal",polarity=-1,weight=.8)]}
        variants=((0.1,"candidate"),(0.3,"alternatives")); opcode=family
    elif family=="candidate_threshold":
        fixture={"atoms":[_atom(prefix+":seed",clamp=True),_atom(prefix+":goal")],"factors":[_factor(prefix+":f","if_all_then",[prefix+":seed"],prefix+":goal",weight=.6)]}
        variants=((0.7,"unknown"),(0.5,"candidate")); opcode=family
    else:
        atoms=[_atom(prefix+":a0",clamp=True)]+[_atom(prefix+f":a{i}") for i in range(1,5)]
        fixture={"atoms":atoms,"factors":[_factor(prefix+f":f{i}","if_all_then",[prefix+f":a{i}"],prefix+f":a{i+1}") for i in range(4)]}
        variants=((2,"incomplete_equilibrium"),(8,"candidate")); opcode="maximum_sweeps"
    target=fixture["atoms"][-1]["id"]
    output=[]
    for side,(value,expected) in zip(("low","high"),variants):
        root={**BASE_ROOT,opcode:value}
        output.append({"case_id":f"causal-{family}-{seed}-{side}","family":family,"pair_id":f"{family}-{seed}","root":root,"fixture":fixture,
                       "query":{"query_id":f"q-{family}-{seed}","target":target,"polarity":1},"expected":expected})
    return output


def panel():
    rows=[]
    for family in ("active_operators","source_multiplier","conjunction_mode","path_decay","alternative_margin","candidate_threshold","maximum_sweeps"):
        for seed in range(8): rows.extend(causal(family,seed))
    base=causal("source_multiplier",0)[1]
    for seed in range(8):
        for attack in ("missing","unknown","duplicate","factual_port"):
            rows.append({**base,"case_id":f"negative-{attack}-{seed}","family":"negative","pair_id":None,"root_attack":attack,"expected":"quarantine"})
    for index in range(16):
        row={**base,"case_id":f"irrelevant-{index}","family":"irrelevant","pair_id":None,"root":{**base["root"],"profile_id":"root-signed-v1-alias" if index%2 else "root-signed-v1"},"expected":"candidate"}; rows.append(row)
    for index in range(16): rows.append({**base,"case_id":f"permutation-{index}","family":"permutation","pair_id":None,"reverse":bool(index%2),"expected":"candidate"})
    for index in range(16): rows.append({**base,"case_id":f"replay-{index}","family":"replay","pair_id":None,"expected":"candidate"})
    assert len(rows)==192
    return rows


def preflight():
    return causal("active_operators",0)+causal("source_multiplier",0)+[
        row for row in panel() if row["case_id"] in {f"negative-{name}-0" for name in ("missing","unknown","duplicate","factual_port")}
    ]
