from .helpers import ask_review, build_runtime, compile_review


def test_target_decisions_are_positive_categorical_only(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora requires Requirement R7. Test T7 tests Change Aurora. Test T7 fails.")
    result = ask_review(runtime)
    field = runtime.store.read_json(
        runtime.store.base / "bea" / "fields" / f"{result.field_sha256}.json"
    )
    atoms = {item["atom_id"]: item for item in field["atoms"]}
    assert {item["arguments"][-1] for item in atoms.values() if item["predicate"] == "decision"} == {
        "approve", "request_changes", "reject", "unknown"
    }
    assert not any(
        factor["outcome"]["polarity"] < 0
        and atoms[factor["outcome"]["atom_id"]]["predicate"] == "decision"
        for factor in field["factors"]
    )

