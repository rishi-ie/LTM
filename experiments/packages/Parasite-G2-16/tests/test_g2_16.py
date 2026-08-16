from pathlib import Path

from parasite_g2_16.attention import SharedAttention
from parasite_g2_16.compiler import compile_text
from parasite_g2_16.corpus import generate


def test_elementwise_compilation_has_all_bands() -> None:
    result = compile_text("x", "Claim amber supports claim birch.", "E")
    assert result.disposition == "accept"
    assert {item.band for item in result.elements} == {"content", "operator", "role", "context", "provenance", "geometry", "identity", "region", "integrity"}
    assert tuple(role for role, _ in result.relations[0].ports) == ("evidence", "claim")


def test_ambiguous_text_commits_nothing() -> None:
    result = compile_text("x", "Claim amber was reviewed. It supports claim birch and claim cedar.", "E")
    assert result.disposition == "clarification_required"
    assert not result.relations


def test_generated_programs_round_trip() -> None:
    cases = generate(100, 7)
    results = [compile_text(row.case_id, row.text, "E") for row in cases]
    assert sum(row.disposition == result.disposition for row, result in zip(cases, results, strict=True)) == 100


def test_single_attention_forward() -> None:
    root = Path(__file__).resolve().parents[4]
    attention = SharedAttention(root)
    result = compile_text("x", "Claim amber supports claim birch.", "E", attention)
    assert result.encoder_forwards == 1
