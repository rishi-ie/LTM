from .helpers import build_runtime, compile_review


def test_generation_retraction_and_integrity(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora is proposed.")
    before = runtime.store.current_generation()["generation_sha256"]
    after = runtime.store.retract_source("review")
    assert before != after
    assert runtime.store.verify() == (True, ())

