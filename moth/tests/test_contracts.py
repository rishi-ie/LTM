from moth.hashing import digest, seal, verify_seal


def test_domain_separated_hash_and_seal():
    assert digest({"a": 1}, "a") != digest({"a": 1}, "b")
    value = seal({"a": 1}, "sha", "test/1")
    verify_seal(value, "sha", "test/1")

