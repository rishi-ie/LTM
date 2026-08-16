from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path

from .contracts import SentenceGeometry, SentenceOccurrence

MODEL_REVISION = "all-MiniLM-L6-v2:53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db"


def resolve_model_root(repository_root: Path) -> Path:
    configured = os.environ.get("G223_MODEL_ROOT")
    candidates = [
        Path(configured) if configured else None,
        repository_root / ".models" / "all-MiniLM-L6-v2",
        Path("/Users/rishi/work/ltm/.models/all-MiniLM-L6-v2"),
    ]
    for candidate in candidates:
        if candidate and (candidate / "model.safetensors").is_file():
            return candidate
    raise FileNotFoundError("G223_MINILM_NOT_FOUND")


def _normalized(row: tuple[float, ...]) -> tuple[float, ...]:
    norm = math.sqrt(sum(value * value for value in row))
    return tuple(value / norm for value in row) if norm else row


def _vector_hash(row: tuple[float, ...]) -> str:
    return hashlib.sha256(repr(tuple(round(value, 9) for value in row)).encode()).hexdigest()


class BatchedMiniLM:
    def __init__(self, repository_root: Path) -> None:
        import torch

        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        self.model_root = resolve_model_root(repository_root)
        self.model_hashes = assert_model_hashes(self.model_root)
        self.encoder = OnePassMiniLM(self.model_root)
        self.encoder.eval()
        for parameter in self.encoder.parameters():
            parameter.requires_grad = False
        self.parameter_count = sum(parameter.numel() for parameter in self.encoder.parameters())
        self.trainable_parameters = sum(parameter.numel() for parameter in self.encoder.parameters() if parameter.requires_grad)
        self.batch_forwards = 0
        torch.set_num_threads(min(4, max(1, torch.get_num_threads())))

    def wordpiece_count(self, text: str) -> int:
        return len(self.encoder.tokenizer(text, add_special_tokens=True, truncation=False)["input_ids"])

    def encode(self, sentences: tuple[SentenceOccurrence, ...], batch_size: int = 64) -> tuple[tuple[SentenceGeometry, ...], int]:
        import torch

        complete = [row for row in sentences if self.wordpiece_count(row.exact_text) <= 128]
        vectors: dict[str, tuple[float, ...]] = {}
        self.batch_forwards = 0
        for start in range(0, len(complete), batch_size):
            chunk = complete[start : start + batch_size]
            tokens = self.encoder.tokenizer(
                [row.exact_text for row in chunk], padding=True, truncation=False,
                max_length=128, return_offsets_mapping=True, return_tensors="pt",
            )
            offsets = tokens.pop("offset_mapping")
            input_ids = tokens["input_ids"]
            attention_mask = tokens["attention_mask"]
            extra = {key: value for key, value in tokens.items() if key not in {"input_ids", "attention_mask"}}
            with torch.no_grad():
                states = self.encoder(input_ids, attention_mask, **extra)
            self.batch_forwards += 1
            for index, row in enumerate(chunk):
                usable = attention_mask[index].bool() & offsets[index].ne(0).any(dim=1)
                selected = states[index][usable]
                pooled = tuple(float(value) for value in selected.mean(0)) if len(selected) else ()
                vectors[row.sentence_id] = _normalized(pooled)
        geometries = tuple(
            SentenceGeometry(
                sentence.sentence_id, MODEL_REVISION, vectors.get(sentence.sentence_id, ()),
                _vector_hash(vectors[sentence.sentence_id]) if sentence.sentence_id in vectors else hashlib.sha256(b"").hexdigest(),
                sentence.sentence_id in vectors,
            )
            for sentence in sentences
        )
        return geometries, self.batch_forwards


def shuffled_geometries(rows: tuple[SentenceGeometry, ...]) -> tuple[SentenceGeometry, ...]:
    vectors = [row.vector for row in rows]
    if len(vectors) > 1:
        vectors = vectors[1:] + vectors[:1]
    return tuple(
        SentenceGeometry(row.sentence_id, row.model_revision, vector, _vector_hash(vector), row.complete)
        for row, vector in zip(rows, vectors)
    )

