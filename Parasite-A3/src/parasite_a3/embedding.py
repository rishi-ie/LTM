from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np


class MiniLMEmbedder:
    def __init__(self, model_path: Path, *, offline: bool = True):
        self.model_path = model_path
        self.offline = offline
        self._model = None

    def manifest(self) -> dict[str, object]:
        if not self.model_path.is_dir():
            raise FileNotFoundError("A3_MODEL_MISSING")
        files = {}
        for path in sorted(p for p in self.model_path.rglob("*") if p.is_file()):
            files[str(path.relative_to(self.model_path))] = hashlib.sha256(path.read_bytes()).hexdigest()
        return {"model": "all-MiniLM-L6-v2", "path": str(self.model_path), "files": files, "file_count": len(files)}

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(str(self.model_path), local_files_only=self.offline)
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        vectors = self._load().encode(texts, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


class TestEmbedder:
    """Deterministic, dependency-free embedder used only by unit tests."""
    __test__ = False
    def __init__(self, dimensions: int = 32): self.dimensions = dimensions
    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in text.lower().split():
                digest = hashlib.sha256(token.encode()).digest()
                out[row, int.from_bytes(digest[:4], "big") % self.dimensions] += 1
            norm = np.linalg.norm(out[row])
            if norm: out[row] /= norm
        return out
