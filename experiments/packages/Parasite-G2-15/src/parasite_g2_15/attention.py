"""The one-forward shared MiniLM boundary used by every learned route."""

from __future__ import annotations

from pathlib import Path


class SharedAttention:
    def __init__(self, root: Path) -> None:
        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        self._model = OnePassMiniLM(root / ".models" / "all-MiniLM-L6-v2")
        self.model_hashes = assert_model_hashes(root / ".models" / "all-MiniLM-L6-v2")

    @property
    def forwards(self) -> int:
        return self._model.forward_calls

    def encode(self, source_id: str, text: str):
        return self._model.encode(source_id, text)
