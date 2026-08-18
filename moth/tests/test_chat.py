from .helpers import build_runtime


def test_same_turn_evidence_is_visible_and_assistant_is_not_compiled(tmp_path):
    runtime = build_runtime(tmp_path)
    runtime.activate_dimension("main", "software-review-v1")
    turn, result = runtime.chat_turn(
        "main",
        "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. "
        "Test T7 tests Change Aurora. Test T7 passes. Should we approve Change Aurora?",
        use_minimax=False,
    )
    assert turn
    assert result and result.disposition == "approve"
    assert all(
        artifact["source"]["text"] != result.response_text
        for artifact in runtime.store.scoped_artifacts("main", "global")
    )

