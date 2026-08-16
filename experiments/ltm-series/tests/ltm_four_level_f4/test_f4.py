from __future__ import annotations

from copy import deepcopy

import pytest

from ltm_four_level_f4.cases import causal_cases, document, panel, primary_source, put_fact, query, root_template
from ltm_four_level_f4.core import compile_root
from ltm_four_level_f4.runtime import RealityRuntime


def test_locked_panel_shape():
    rows = panel()
    assert len(rows) == 384 and len({row["case_id"] for row in rows}) == 384
    assert len({row["pair_id"] for row in rows if row.get("pair_id")}) == 80
    assert sum(row["category"] == "revision" for row in rows) == 64
    assert sum(row["category"] == "holdout" for row in rows) == 32


def test_weight_and_secondary_compose_without_session_leak(tmp_path):
    runtime = RealityRuntime(tmp_path); runtime.bootstrap(root_template()); runtime.compile_primary(primary_source("compose"))
    target = "compose:goal"; context = "compose:context"
    runtime.apply(document("compose:w", "weight", "r1", [put_fact("op:w", "weight", target)]))
    runtime.apply(document("compose:s", "secondary", "r1", [put_fact("op:s", "context", context)], session="one"))
    assert runtime.ask(query("one", target, "one"))["disposition"] == "candidate"
    assert runtime.ask(query("two", context, "two"))["disposition"] == "unknown"


def test_correction_removes_old_signed_influence(tmp_path):
    runtime = RealityRuntime(tmp_path); runtime.bootstrap(root_template()); runtime.compile_primary(primary_source("correction")); target = "correction:goal"
    runtime.apply(document("correction", "weight", "r1", [put_fact("op:1", "old", target)]))
    correction = document("correction", "weight", "r2", [{"operation_id": "op:x", "op": "retract", "target_unit_id": "old", "reason": "wrong sign"}, put_fact("op:2", "new", target, "negative")], parent="r1")
    runtime.apply(correction); result = runtime.ask(query("corrected", target))
    assert result["selected"] == -1 and not any("old" in unit for unit in result["support"])


def test_root_only_weight_operator_change_is_causal(tmp_path):
    low, high = causal_cases()[16:18]
    outputs = []
    for index, case in enumerate((low, high)):
        runtime = RealityRuntime(tmp_path / str(index)); runtime.bootstrap(case["root"]); runtime.compile_primary(case["primary"]); runtime.apply(case["documents"][0]); outputs.append(runtime.ask(case["query"])["disposition"])
    assert outputs == ["unknown", "candidate"]


def test_invalid_revision_is_atomic(tmp_path):
    runtime = RealityRuntime(tmp_path); runtime.bootstrap(root_template()); runtime.compile_primary(primary_source("atomic")); first = document("atomic", "weight", "r1", [put_fact("op:1", "one", "atomic:goal")]); runtime.apply(first); before = runtime.data["active_state"]
    bad = document("atomic", "weight", "r3", [put_fact("op:2", "two", "atomic:two")], parent="wrong")
    with pytest.raises(ValueError, match="SOURCE_PARENT_REVISION_INVALID"): runtime.apply(bad)
    unknown = document("atomic", "weight", "r2", [put_fact("op:3", "three", "atomic:three", invented=True)], parent="r1")
    with pytest.raises(ValueError, match="SOURCE_FIELD_UNKNOWN"): runtime.apply(unknown)
    assert runtime.data["active_state"] == before and runtime.verify()["verified"]


def test_root_cannot_change_scope_or_enable_code():
    root = root_template(); root["tier_contracts"]["secondary"]["scope"] = "reality"
    with pytest.raises(ValueError, match="ROOT_SCOPE_INVALID"): compile_root(root)
    root = root_template(); root["instructions"].append("execute_python")
    with pytest.raises(ValueError, match="ROOT_INSTRUCTION_INVALID"): compile_root(root)


def test_clear_restart_and_rollback(tmp_path):
    runtime = RealityRuntime(tmp_path); runtime.bootstrap(root_template()); runtime.compile_primary(primary_source("life")); target = "life:goal"; runtime.apply(document("life", "secondary", "r1", [put_fact("op:1", "fact", target)])); before = runtime.data["active_state"]
    runtime.clear_session("session-a", "user clear"); assert runtime.ask(query("clear", target))["disposition"] == "unknown"
    restarted = RealityRuntime(tmp_path); assert restarted.verify()["verified"]
    restarted.activate_state(before); assert restarted.ask(query("rollback", target))["disposition"] == "candidate"


def test_missing_root_declaration_has_no_default():
    root = deepcopy(root_template()); root["optimizer"].pop("candidate_threshold")
    with pytest.raises(ValueError, match="ROOT_OPTIMIZER_INCOMPLETE"): compile_root(root)
