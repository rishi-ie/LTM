from __future__ import annotations

from pathlib import Path


class SharedAttention:
    """One shared MiniLM call; all heads consume this same sentence state."""

    def __init__(self, root: Path) -> None:
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        model = root / ".models" / "all-MiniLM-L6-v2"
        self.encoder = OnePassMiniLM(model)
        self.model_hashes = assert_model_hashes(model)

    def encode(self, case_id: str, text: str) -> tuple[tuple[float, ...], int]:
        self.encoder.forward_calls = 0
        state = self.encoder.encode(case_id, text)
        return state.sentence_state, self.encoder.forward_calls
