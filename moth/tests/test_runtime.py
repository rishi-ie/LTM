from .helpers import ask_review, build_runtime, compile_review


def test_approve_request_changes_reject_and_unknown(tmp_path):
    runtime = build_runtime(tmp_path / "approve")
    compile_review(runtime, "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. Test T7 tests Change Aurora. Test T7 passes.")
    assert ask_review(runtime).disposition == "approve"

    runtime = build_runtime(tmp_path / "repair")
    compile_review(runtime, "Change Aurora requires Requirement R7. Test T7 tests Change Aurora. Test T7 fails.")
    assert ask_review(runtime).disposition == "request_changes"

    runtime = build_runtime(tmp_path / "reject")
    compile_review(runtime, "Change Aurora violates Invariant Safety.")
    assert ask_review(runtime).disposition == "reject"

    runtime = build_runtime(tmp_path / "unknown")
    compile_review(runtime, "Change Aurora is proposed.")
    assert ask_review(runtime).disposition == "unknown"

