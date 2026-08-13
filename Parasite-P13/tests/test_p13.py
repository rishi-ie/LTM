from parasite_p13.runner import discover, make_world, parse_policy
from parasite_v052.overlay import retrieve, validate_overlay


def test_discovery_is_request_local_and_ordered():
    world = make_world("t", 5, "implication")
    hypotheses = discover(world["records"], "query t5")
    assert [h["source"] for h in hypotheses] == [f"t-{i}" for i in range(5)]
    assert all(h["target"] == f"t-{i+1}" for i, h in enumerate(hypotheses))


def test_policy_canonicalization_and_rejection():
    policy = parse_policy("prefer audited sources; decay paths by 0.9")
    assert dict(policy)["path_decay"] == "0.9" and dict(policy)["source_multiplier"] == "1.2"
    try:
        parse_policy("invent facts")
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported policy accepted")


def test_real_overlay_is_request_local_and_fail_closed():
    rows = ({"occurrence_id":"o1","text":"Division always returns a float."},)
    selected = retrieve("Does division return a float?", rows)
    proposal = {"atoms":[{"key":"a","predicate":"division_returns_float","arguments":["division"],"polarity":1,"evidence":rows[0]["text"],"clamped":True}],"factors":[],"query_target":"a","query_polarity":1}
    overlay, boundary = validate_overlay("question", "generation", selected, proposal, proposal)
    assert boundary == "ANSWER_AUTHORIZED" and overlay and overlay.generation_hash == "generation"
    rejected, boundary = validate_overlay("question", "generation", selected, proposal, {"rejected":True})
    assert rejected is None and boundary == "TOPOLOGY_REJECTED"
