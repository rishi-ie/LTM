from __future__ import annotations

import pytest

from ltm_four_level_f2.cases import causal, panel, preflight
from ltm_four_level_f2.runtime import build_program, execute


def test_panel_is_locked():
    rows=panel()
    assert len(rows)==320 and len(preflight())==16
    assert len({row["case_id"] for row in rows})==320
    assert len({row["pair_id"] for row in rows if row["pair_id"]})==112


@pytest.mark.parametrize("family",("primary_identity","primary_reasoning","secondary_context","secondary_correction","weight_rule","three_tier_tension"))
def test_representative_causality(family):
    for case in causal(family,0):
        result=execute(build_program(case["fixture"]),case["query"])
        assert all(result[key]==value or (isinstance(value,float) and abs(result[key]-value)<1e-6) for key,value in case["expected"].items())


def test_root_is_fixed_and_legacy_general_is_rejected():
    case=causal("weight_fact",0)[0]
    with pytest.raises(ValueError,match="ROOT_GENERATION_NOT_FIXED"):
        execute(build_program(case["fixture"],attack="root_mutation"),case["query"])
    case["fixture"]["facts"][0]["tier"]="general"
    with pytest.raises(ValueError,match="TIER_INVALID"):
        execute(build_program(case["fixture"]),case["query"])


def test_session_isolation():
    case=next(row for row in panel() if row["case_id"]=="isolation-0")
    result=execute(build_program(case["fixture"]),case["query"])
    assert result["selected"]==1 and result["tension"]==0
