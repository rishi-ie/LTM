from .helpers import ask_review, build_runtime, compile_review


def test_generic_test_conflict_closes_to_unknown(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(
        runtime,
        "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. "
        "Test T7 tests Change Aurora. Test T7 passes. Test T7 fails.",
    )
    result = ask_review(runtime)
    assert result.disposition == "unknown"
    program = runtime.store.read_json(
        runtime.store.base / "programs" / f"{result.program_sha256}.json"
    )
    assert any(item.startswith("unresolved_conflict") for item in program["conflicts"])


def test_generic_requirement_conflict_closes_to_unknown(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(
        runtime,
        "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. "
        "Change Aurora does not satisfy Requirement R7. Test T7 tests Change Aurora. Test T7 passes.",
    )
    assert ask_review(runtime).disposition == "unknown"


def test_unregistered_target_predicate_is_not_silently_ignored(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(
        runtime,
        "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. "
        "Test T7 tests Change Aurora. Test T7 passes. Change Aurora is mysteriously frobulated.",
    )
    result = ask_review(runtime)
    assert result.disposition == "unknown"
    program = runtime.store.read_json(
        runtime.store.base / "programs" / f"{result.program_sha256}.json"
    )
    assert program["rejected"][0]["rejection_reason"] == "unregistered_construction"
