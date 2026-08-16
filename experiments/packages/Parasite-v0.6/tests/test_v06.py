from __future__ import annotations

from copy import deepcopy

import pytest

from parasite_v06.compiler import document_hash
from parasite_v06.runtime import ParasiteRuntime


def root(*rows):
    rows = rows or (("response_style", "detailed"),)
    return {"tenant_id":"t","reality_id":"r","source_id":"root","source_text":"root-v1","units":[
        {"tier":"root","kind":"config","payload":{"opcode":key,"value":value}} for key,value in rows
    ]}


def document(units, source="facts"):
    return {"tenant_id":"t","reality_id":"r","source_id":source,"source_text":source,"units":units}


def fact(tier, key, polarity=1, **extra):
    return {"tier":tier,"kind":"fact","payload":{"key":key},"polarity":polarity,**extra}


def ask(runtime, target, session=None, query="q"):
    return runtime.ask({"tenant_id":"t","reality_id":"r","query_id":query,"target":target,"session_id":session})


def test_compilation_is_order_invariant_and_atomic(tmp_path):
    units=[fact("weight","rain"), fact("primary","sun")]
    assert document_hash(document(units)) == document_hash(document(list(reversed(units))))
    runtime=ParasiteRuntime(tmp_path/"state.json"); runtime.init(root())
    with pytest.raises(ValueError, match="UNIT_TIER_OR_KIND_INVALID"):
        runtime.compile(document([{"tier":"invalid","kind":"fact","payload":{"key":"x"}}]))
    with pytest.raises(ValueError, match="UNIT_TIER_OR_KIND_INVALID"):
        runtime.compile(document([fact("general","legacy")]))
    assert runtime.inspect()["tier_counts"]["weight"] == 0


def test_root_causality_and_rollback(tmp_path):
    runtime=ParasiteRuntime(tmp_path/"state.json")
    first=root(("primary_weight",1.0),("weight_weight",0.4)); runtime.init(first); first_generation=runtime.inspect()["active_generation"]
    runtime.compile(document([fact("primary","claim"),fact("weight","claim",-1)]))
    assert ask(runtime,"claim")["selected_polarity"] == 1
    second=root(("primary_weight",0.4),("weight_weight",1.0)); second["source_text"]="root-v2"; runtime.compile(second)
    assert ask(runtime,"claim",query="q2")["selected_polarity"] == -1
    runtime.activate_generation(first_generation)
    assert ask(runtime,"claim",query="q3")["selected_polarity"] == 1
    assert runtime.verify()["verified"] is True


def test_root_safety_and_operator_causality(tmp_path):
    runtime=ParasiteRuntime(tmp_path/"state.json")
    with pytest.raises(ValueError, match="ROOT_OPCODE_INVALID"):
        runtime.init(root(("disable_verification",True)))
    runtime.init(root(("active_operators",["if_all_then"])))
    runtime.compile(document([
        fact("weight","a"), fact("weight","b",-1),
        {"tier":"weight","kind":"rule","payload":{"operator":"if_any_then","inputs":["a","b"],"outcome":"out"}},
    ]))
    assert ask(runtime,"out")["disposition"] == "unknown"
    updated=root(("active_operators",["if_any_then"])); updated["source_text"]="root-v2"; runtime.compile(updated)
    assert ask(runtime,"out",query="q2")["disposition"] == "candidate"


def test_root_numeric_conjunction_decay_and_margin_causality(tmp_path):
    state=tmp_path/"state.json"; runtime=ParasiteRuntime(state)
    runtime.init(root(("source_multiplier",0.4)))
    runtime.compile(document([fact("weight","direct")]))
    assert ask(runtime,"direct")["disposition"] == "unknown"
    boosted=root(("source_multiplier",1.0)); boosted["source_text"]="root-boosted"; runtime.compile(boosted)
    assert ask(runtime,"direct",query="boosted")["disposition"] == "candidate"
    runtime.compile(document([fact("weight","a"), {"tier":"weight","kind":"rule","payload":{"operator":"if_all_then","inputs":["a","b"],"outcome":"all"}}],"rules"))
    assert ask(runtime,"all",query="all")["disposition"] == "unknown"
    quorum=root(("conjunction_mode","quorum")); quorum["source_text"]="root-quorum"; runtime.compile(quorum)
    assert ask(runtime,"all",query="quorum")["disposition"] == "candidate"
    runtime.compile(document([{ "tier":"weight","kind":"rule","payload":{"operator":"if_all_then","inputs":["direct"],"outcome":"decayed"}}],"decay-rule"))
    decayed=root(("path_decay",0.4)); decayed["source_text"]="root-decay"; runtime.compile(decayed)
    assert ask(runtime,"decayed",query="decay")["disposition"] == "unknown"
    no_decay=root(("path_decay",1.0)); no_decay["source_text"]="root-no-decay"; runtime.compile(no_decay)
    assert ask(runtime,"decayed",query="no-decay")["disposition"] == "candidate"
    runtime.compile(document([fact("primary","margin"),fact("weight","margin",-1)],"margin"))
    assert ask(runtime,"margin",query="narrow")["disposition"] == "candidate"
    wide=root(("alternative_margin",0.5)); wide["source_text"]="root-wide"; runtime.compile(wide)
    assert ask(runtime,"margin",query="wide")["disposition"] == "alternatives"


def test_primary_identity_general_restart_secondary_correction_and_clear(tmp_path):
    state=tmp_path/"state.json"; runtime=ParasiteRuntime(state); runtime.init(root())
    runtime.compile(document([
        {"tier":"primary","kind":"identity","payload":{"name":"Iris"}}, fact("weight","stable"),
        fact("secondary","private",session_id="a",id="a-fact"), fact("secondary","private",-1,session_id="b",id="b-fact"),
    ]))
    assert ask(runtime,"stable")["disposition"] == "candidate"
    assert ask(runtime,"private","a")["selected_polarity"] == 1
    assert ask(runtime,"private","b")["selected_polarity"] == -1
    assert runtime.inspect()["identity"] == "Iris"
    runtime.compile(document([{"tier":"secondary","kind":"correction","session_id":"a","payload":{"target":"a-fact"}}],"correct"))
    assert ask(runtime,"private","a",query="after-correct")["disposition"] == "unknown"
    assert runtime.clear_session("b") == 1
    assert ask(runtime,"private","b",query="after-clear")["disposition"] == "unknown"
    restarted=ParasiteRuntime(state)
    assert ask(restarted,"stable",query="restart")["disposition"] == "candidate"
    assert restarted.inspect()["identity"] == "Iris"


def test_conflict_disclosure_abstention_explain_and_isolation(tmp_path):
    runtime=ParasiteRuntime(tmp_path/"state.json"); runtime.init(root(("alternative_margin",0.5)))
    runtime.compile(document([fact("primary","conflict"), fact("weight","conflict",-1)]))
    result=ask(runtime,"conflict",query="conflict-q")
    assert result["disposition"] == "alternatives" and result["tension"] > 0
    assert runtime.explain("conflict-q")["verified"] is True
    assert ask(runtime,"missing",query="missing")["reason"] == "TARGET_UNSUPPORTED"
    with pytest.raises(ValueError, match="REALITY_OR_TENANT_ISOLATION"):
        runtime.ask({"tenant_id":"other","reality_id":"r","query_id":"x","target":"conflict"})
