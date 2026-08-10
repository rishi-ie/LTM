from parasite_g2_17.compiler import compile_text
from parasite_g2_17.corpus import generate


def test_all_element_heads_emit_proposals() -> None:
    result = compile_text("x", "Claim amber supports claim birch.", "E")
    assert {proposal.band for proposal in result.proposals} == {"content", "operator", "role", "context", "identity"}
    assert result.relations[0].ports == (("evidence", "claim:amber:0"), ("claim", "claim:birch:1"))


def test_direction_and_atomic_ambiguity() -> None:
    result = compile_text("x", "Claim amber was reviewed. It supports claim birch and claim cedar.", "E")
    assert result.disposition == "clarification_required"
    assert result.relations == ()


def test_generated_replay() -> None:
    rows = generate(100, 17)
    assert all(compile_text(row.case_id, row.text, "E").disposition == row.disposition for row in rows)


def test_unsupported_text_quarantines() -> None:
    assert compile_text("x", "A complicated unfamiliar sentence.", "E").disposition == "quarantine"
