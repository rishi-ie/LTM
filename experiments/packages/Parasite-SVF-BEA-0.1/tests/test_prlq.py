from parasite_svf.prlq import _conversation, identity_serial, program_profile, project


def _encoded(text):
    words = text.split()
    offsets, left = [], 0
    for word in words:
        start = text.index(word, left)
        offsets.append((start, start + len(word)))
        left = start + len(word)
    import numpy as np

    vectors = np.eye(max(len(words), 2), 2, dtype=float)
    return {"text": text, "ids": tuple(range(len(words))), "offsets": tuple(offsets), "vectors": vectors}


def test_identity_serial_is_canonical():
    assert identity_serial(" Change  Aurora ") == identity_serial("change aurora")


def test_runtime_program_grounds_approval_without_selecting_it():
    target, sentences = _conversation("Unit", "approve")
    case = {"case_id": "unit", "conversation": [{"text": text} for text in sentences], "question": f"Should we approve {target}?", "profile": "combined", "expected": "approve"}
    projection = project(case, [_encoded(text) for text in sentences], program_profile())
    assert ("approval_ready", (identity_serial(target),)) in projection["facts"]
    assert ("decision", (identity_serial(target), "approve")) in projection["facts"]
    assert any(row["rule"] == "approve-ready" for row in projection["derivations"])


def test_critical_violation_has_reject_lineage():
    target, sentences = _conversation("Critical", "reject")
    case = {"case_id": "critical", "conversation": [{"text": text} for text in sentences], "question": f"Should we approve {target}?", "profile": "combined", "expected": "reject"}
    projection = project(case, [_encoded(text) for text in sentences], program_profile())
    assert any(row["rule"] == "reject-critical" for row in projection["derivations"])
