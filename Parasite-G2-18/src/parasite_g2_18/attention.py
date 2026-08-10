from __future__ import annotations

from pathlib import Path


class SharedAttention:
    """One shared MiniLM pass; proposal heads receive only this state."""

    def __init__(self, repository_root: Path):
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        model = repository_root / ".models" / "all-MiniLM-L6-v2"
        self.encoder = OnePassMiniLM(model)
        self.model_hashes = assert_model_hashes(model)
        self.parameter_count = sum(parameter.numel() for parameter in self.encoder.model.parameters())

    def encode(self, source_id: str, text: str) -> tuple[tuple[float, ...], int]:
        self.encoder.forward_calls = 0
        state = self.encoder.encode(source_id, text)
        return state.sentence_state, self.encoder.forward_calls
