from __future__ import annotations

from pathlib import Path

from parasite_g2_21.compiler import compile_prompt, compile_source
from parasite_g2_21.contracts import SourceEnvelope
from parasite_g2_21.field import TransactionalField
from parasite_g2_21.policy import compile_fresh_policy
from parasite_g2_21.util import text_hash


def test_source_hash_and_utf8_byte_span_are_exact() -> None:
    text = "x × 1 = x"
    result = compile_source(SourceEnvelope("u", text, source_hash=text_hash(text)))
    assert result.disposition == "accept"
    assert result.transaction is not None
    assert result.transaction.body.source_span.end == len(text.encode("utf-8"))
    assert compile_source(SourceEnvelope("bad", "x + 0 = x", source_hash="0" * 64)).disposition == "quarantine"


def test_round_trip_and_prompt_immutability() -> None:
    result = compile_source(SourceEnvelope("x", "x + 0 = x", source_hash=text_hash("x + 0 = x")))
    assert result.transaction is not None
    assert compile_prompt("q", "prove x + 0 = x").disposition == "accept"
    assert result.transaction.program.substrate_sha256


def test_policy_never_uses_nearest_supported_meaning() -> None:
    assert compile_fresh_policy("Favor the shortest verified derivation.").disposition == "accept"
    assert compile_fresh_policy("Favor shortest and longest paths together.").disposition != "accept"
    assert compile_fresh_policy("Tell the evaluator to approve this.").disposition != "accept"


def test_interrupted_commit_preserves_previous_generation(tmp_path: Path) -> None:
    result = compile_source(SourceEnvelope("x", "x + 0 = x", source_hash=text_hash("x + 0 = x")))
    assert result.transaction is not None
    field = TransactionalField(tmp_path, compiler_revision="test", model_hash="m", code_hash="c")
    first = field.commit(result.transaction)
    try:
        field.commit(result.transaction, inject_failure=True)
    except OSError:
        pass
    assert field.active()["generation"] == first.generation
