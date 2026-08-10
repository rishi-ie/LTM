from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np


class MiniLM:
    """Pinned offline encoder used only for proposal telemetry and geometry."""

    def __init__(self, model_path: Path) -> None:
        self.model_path = model_path
        self._model = None

    def manifest(self) -> dict[str, object]:
        if not self.model_path.is_dir():
            raise FileNotFoundError("G221_MODEL_MISSING")
        files = {
            str(path.relative_to(self.model_path)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(item for item in self.model_path.rglob("*") if item.is_file())
        }
        return {"model": "all-MiniLM-L6-v2", "path": str(self.model_path), "files": files, "file_count": len(files)}

    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(str(self.model_path), local_files_only=True)
        return np.asarray(self._model.encode(texts, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)
