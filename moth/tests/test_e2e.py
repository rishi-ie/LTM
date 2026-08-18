import json

from moth.qualification import run_panel

from .helpers import ask_review, build_runtime, compile_review


def test_compile_ask_verify_and_provider_free_replay(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. Test T7 tests Change Aurora. Test T7 passes.")
    result = ask_review(runtime)
    replayed = runtime.replay(result.result_sha256)
    assert replayed.result_sha256 == result.result_sha256
    assert replayed.response_text == result.response_text
    assert runtime.store.verify() == (True, ())


def test_registered_preflight_panel_runner(tmp_path):
    runtime = build_runtime(tmp_path)
    panel = {
        "revision": "moth-q1/panel-1",
        "cases": [
            {
                "case_id": "approve-1",
                "sources": [
                    {
                        "source_id": "review",
                        "text": (
                            "Change Aurora requires Requirement R7. "
                            "Change Aurora satisfies Requirement R7. "
                            "Test T7 tests Change Aurora. Test T7 passes."
                        ),
                    }
                ],
                "question": "Should we approve Change Aurora?",
                "dimension_ids": ["software-review-v1"],
                "expected_disposition": "approve",
            }
        ],
        "controls": [],
    }
    panel_path = tmp_path / "panel.json"
    panel_path.write_text(json.dumps(panel), encoding="utf-8")
    report = run_panel(runtime, panel_path, "preflight")
    assert report["classification"] == "MOTH-Q1 PREFLIGHT PASS"
