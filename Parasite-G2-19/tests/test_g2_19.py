from __future__ import annotations

import hashlib

from parasite_g2_19.attention import AttentionState, shuffled
from parasite_g2_19.compiler import compile_paragraph
from parasite_g2_19.contracts import ParagraphRequest


def request(text: str) -> ParagraphRequest:
    return ParagraphRequest("tenant", "reality", "source", hashlib.sha256(text.encode()).hexdigest(), text)


class FakeAttention:
    def __init__(self, state_hash: str = "state-a"):
        self.state_hash = state_hash

    def encode(self, source_id: str, text: str) -> AttentionState:
        return AttentionState(source_id, ((0, len(text)),), ((0.1, 0.2),), (0.1, 0.2), self.state_hash, 1)


def test_one_shared_state_and_one_forward():
    compiled = compile_paragraph(request("The archive opened."), attention=FakeAttention())
    assert compiled.encoder_forwards == 1
    assert compiled.head_trace and {item.hidden_state_hash for item in compiled.head_trace} == {"state-a"}


def test_hidden_state_changes_trace():
    text = "The archive opened."
    first = compile_paragraph(request(text), attention=FakeAttention("a"))
    second = compile_paragraph(request(text), attention=FakeAttention("b"))
    assert first.hidden_state_hash != second.hidden_state_hash
    assert first.transaction_hash != second.transaction_hash


def test_ordered_relation_and_context():
    compiled = compile_paragraph(request("claim amber supports claim birch. The gate is not open."), attention=FakeAttention())
    assert compiled.direct_relations[0].ports[0][0] == "evidence"
    assert any(record.polarity == "negative" for record in compiled.records)


def test_bad_source_is_quarantined():
    bad = ParagraphRequest("tenant", "reality", "source", "0" * 64, "The archive opened.")
    compiled = compile_paragraph(bad, attention=FakeAttention())
    assert compiled.disposition == "quarantine"


def test_shuffle_preserves_shape_but_changes_state_hash():
    state = FakeAttention().encode("s", "text")
    assert shuffled(state).state_hash != state.state_hash
