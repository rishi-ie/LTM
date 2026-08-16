from __future__ import annotations

from parasite_b3.knowledge import audit_macro, manifest, primitives


def test_prior_is_bounded_and_task_independent():
    value = manifest()
    assert value["primitive_count"] <= 160
    assert value["task_specific_bodies"] == 0
    assert len(primitives()) == 13


def test_macro_requires_abstract_support_and_rejects_task_trace():
    value = audit_macro({"operations": ["identity", "recolor"], "support_count": 5, "structural_signatures": ["a", "b", "c"]})
    assert value.operations == ("identity", "recolor")
    try: audit_macro({"operations": ["identity"], "support_count": 5, "structural_signatures": ["a", "b", "c"], "task_id": "x"})
    except ValueError as error: assert str(error) == "MACRO_CONTAMINATION"
    else: raise AssertionError("task-specific macro accepted")
