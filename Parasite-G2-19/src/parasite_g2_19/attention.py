from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AttentionState:
    source_id: str
    offsets: tuple[tuple[int, int], ...]
    token_states: tuple[tuple[float, ...], ...]
    paragraph_state: tuple[float, ...]
    state_hash: str
    forwards: int


class SharedAttention:
    """One MiniLM forward; every head receives the same token states."""

    def __init__(self, repository_root: Path):
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        model = repository_root / ".models" / "all-MiniLM-L6-v2"
        self.encoder = OnePassMiniLM(model)
        self.model_hashes = assert_model_hashes(model)
        self.parameter_count = sum(p.numel() for p in self.encoder.model.parameters())
        self.head_parameter_count = 3 * (384 * 16 + 16)

    def encode(self, source_id: str, text: str) -> AttentionState:
        self.encoder.forward_calls = 0
        encoded = self.encoder.encode(source_id, text)
        payload = repr((encoded.token_offsets, encoded.token_states, encoded.sentence_state)).encode()
        return AttentionState(
            source_id,
            encoded.token_offsets,
            encoded.token_states,
            encoded.sentence_state,
            hashlib.sha256(payload).hexdigest(),
            self.encoder.forward_calls,
        )


def shuffled(state: AttentionState) -> AttentionState:
    """Causal control: preserve shapes while assigning another paragraph's token order."""
    tokens = tuple(reversed(state.token_states))
    payload = repr((state.offsets, tokens, state.paragraph_state)).encode()
    return AttentionState(state.source_id, state.offsets, tokens, state.paragraph_state, hashlib.sha256(payload).hexdigest(), state.forwards)
