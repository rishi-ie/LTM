from __future__ import annotations

from copy import deepcopy

import pytest

from ltm_four_level_f3.cases import causal_cases,panel,primary_source,root_template
from ltm_four_level_f3.core import compile_primary,compile_root,execute
from ltm_four_level_f3.runtime import BootstrapRuntime


def test_locked_panel_shape():
    rows=panel()
    assert len(rows)==256 and len({row["case_id"] for row in rows})==256
    assert len({row["pair_id"] for row in rows if row.get("pair_id")})==64


def test_root_only_operator_change_compiles_different_primary_topology():
    low,high=causal_cases()[:2]
    lp,_=compile_root(low["root"]); hp,_=compile_root(high["root"])
    lprogram,lmeta=compile_primary(lp,low["primary"],tenant="tenant-a",reality="reality-a")
    hprogram,hmeta=compile_primary(hp,high["primary"],tenant="tenant-a",reality="reality-a")
    assert lmeta["source_hash"]==hmeta["source_hash"]
    assert lmeta["projection_signature"]!=hmeta["projection_signature"]
    assert execute(lp,lprogram,low["query"])["disposition"]=="unknown"
    assert execute(hp,hprogram,high["query"])["disposition"]=="candidate"


def test_root_has_no_hidden_defaults():
    root=root_template(); root["optimizer"].pop("candidate_threshold")
    with pytest.raises(ValueError,match="ROOT_OPTIMIZER_INCOMPLETE"): compile_root(root)


def test_unknown_primitive_and_arbitrary_module_fail_closed():
    root=root_template(); root["instructions"].append("execute_python")
    with pytest.raises(ValueError,match="ROOT_INSTRUCTION_INVALID"): compile_root(root)
    root=root_template(); root["module"]="plugin.py"
    with pytest.raises(ValueError,match="ROOT_TEMPLATE_INCOMPLETE"): compile_root(root)


def test_primary_requires_active_root_and_is_atomic(tmp_path):
    runtime=BootstrapRuntime(tmp_path)
    source,_=primary_source("operator_projection",0)
    with pytest.raises(ValueError,match="ROOT_NOT_ACTIVE"): runtime.compile_primary(source)
    runtime.bootstrap(root_template()); broken=deepcopy(source); next(row for row in broken["units"] if row["kind"]=="reasoning_policy").pop("outcome")
    with pytest.raises(ValueError,match="PRIMARY_FIELD_REQUIRED"): runtime.compile_primary(broken)
    assert runtime.inspect()["active_primary"] is None


def test_generation_switch_restart_and_rollback(tmp_path):
    source,query=primary_source("operator_projection",0); runtime=BootstrapRuntime(tmp_path)
    a=runtime.bootstrap(root_template("operator_projection","low"))["root_generation"]; runtime.compile_primary(source); first=runtime.ask(query)
    b=runtime.bootstrap(root_template("operator_projection","high"))["root_generation"]; runtime.compile_primary(source); second=runtime.ask(query)
    restarted=BootstrapRuntime(tmp_path); assert restarted.verify()["verified"] and restarted.ask(query)==second
    restarted.activate_generation(a); assert restarted.ask(query)==first and a!=b


def test_tenant_and_reality_isolation(tmp_path):
    runtime=BootstrapRuntime(tmp_path); runtime.bootstrap(root_template()); source,query=primary_source("operator_projection",0); source["reality_id"]="other"
    with pytest.raises(ValueError,match="REALITY_OR_TENANT_ISOLATION"): runtime.compile_primary(source)


def test_runtime_has_no_profile_name_branching():
    import inspect
    from ltm_four_level_f3 import core
    text=inspect.getsource(core)
    assert "root-all-v1" not in text and "root-any-v1" not in text and "case_id" not in text
