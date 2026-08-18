from .helpers import build_runtime, compile_review


def test_vector_corruption_is_detected(tmp_path):
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora is proposed.")
    artifact = runtime.store.scoped_artifacts("main", "global")[0]
    vector = runtime.store.base / "vectors" / f"{artifact['vector_blob_sha256']}.f32"
    vector.write_bytes(vector.read_bytes() + b"corrupt")
    okay, failures = runtime.store.verify()
    assert not okay
    assert "VECTOR_BLOB_HASH_MISMATCH" in failures

