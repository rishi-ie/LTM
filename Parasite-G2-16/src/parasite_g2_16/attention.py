"""The single shared MiniLM pass used by all learned element heads."""
from __future__ import annotations

from pathlib import Path


class SharedAttention:
    def __init__(self, root: Path) -> None:
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        self._encoder = OnePassMiniLM(root / ".models" / "all-MiniLM-L6-v2")
        self.model_hashes = assert_model_hashes(root / ".models" / "all-MiniLM-L6-v2")

    @property
    def forward_calls(self) -> int:
        return self._encoder.forward_calls

    def encode(self, case_id: str, text: str) -> tuple[tuple[float, ...], int]:
        # G2.11's immutable AttentionState records the per-input count.  The
        # same loaded encoder is reused, but the contract counter is reset for
        # the next independent input rather than implying an extra pass.
        self._encoder.forward_calls = 0
        before = self.forward_calls
        state = self._encoder.encode(case_id, text)
        return state.sentence_state, self.forward_calls - before
