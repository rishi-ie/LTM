"""Topology-neutral BGE token-field compiler."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Protocol

import numpy as np

from .contracts import CompiledSourceArtifact, SentenceAnchor, SourceEnvelope, TokenAnchor
from .hashing import content_sha256, digest

SENTENCE = re.compile(r"\S(?:.*?)(?:[.!?](?=\s|$)|(?=\n)|$)", re.DOTALL)


def byte_offset(text: str, char_offset: int) -> int:
    return len(text[:char_offset].encode("utf-8"))


def segment(text: str) -> tuple[tuple[int, int, str], ...]:
    rows = []
    for match in SENTENCE.finditer(text):
        start, end = match.span()
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start < end:
            rows.append((start, end, text[start:end]))
    return tuple(rows)


class TokenEncoder(Protocol):
    width: int
    root_sha256: str

    def encode(
        self, text: str
    ) -> tuple[
        list[int],
        list[str],
        list[tuple[int, int]],
        np.ndarray,
        list[tuple[int, int, bool]],
    ]: ...


class BGEEncoder:
    """Lazy, local-only BGE encoder; it is never needed by request execution."""

    def __init__(self, model_path: str | Path):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.path = Path(model_path).resolve()
        if not self.path.is_dir():
            raise ValueError("BGE_MODEL_MISSING")
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(self.path), use_fast=True, local_files_only=True
        )
        self.model = AutoModel.from_pretrained(str(self.path), local_files_only=True)
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        torch.set_num_threads(1)
        self.width = int(self.model.config.hidden_size)
        manifest = []
        for path in sorted(item for item in self.path.rglob("*") if item.is_file()):
            manifest.append((str(path.relative_to(self.path)), content_sha256(path.read_bytes())))
        self.root_sha256 = digest(manifest, "moth/encoder-root/1")
        self.manifest_sha256 = digest(manifest, "moth/model-manifest/1")

    def encode(self, text: str):
        import torch

        encoded = self.tokenizer(
            text,
            add_special_tokens=False,
            return_offsets_mapping=True,
            truncation=False,
        )
        offsets = [tuple(map(int, item)) for item in encoded["offset_mapping"]]
        ids = [int(item) for item in encoded["input_ids"]]
        tokens = self.tokenizer.convert_ids_to_tokens(ids)
        starts = list(range(0, len(ids), 192)) or [0]
        if starts and starts[-1] + 254 >= len(ids):
            starts = [item for item in starts if item == 0 or starts[starts.index(item) - 1] + 254 < len(ids)]
        candidates: dict[int, list[tuple[float, int, int, np.ndarray]]] = {
            index: [] for index in range(len(ids))
        }
        for window_index, start in enumerate(starts):
            chunk = ids[start : start + 254]
            if self.tokenizer.cls_token_id is None or self.tokenizer.sep_token_id is None:
                raise ValueError("TOKENIZER_SPECIAL_TOKENS_MISSING")
            window_ids = [self.tokenizer.cls_token_id, *chunk, self.tokenizer.sep_token_id]
            prepared = {
                "input_ids": torch.tensor([window_ids], dtype=torch.long),
                "attention_mask": torch.ones((1, len(window_ids)), dtype=torch.long),
                "token_type_ids": torch.zeros((1, len(window_ids)), dtype=torch.long),
            }
            with torch.inference_mode():
                states = (
                    self.model(**prepared, return_dict=True)
                    .last_hidden_state[0]
                    .cpu()
                    .numpy()
                )
            mask = [1, *([0] * len(chunk)), 1]
            content_positions = [index for index, special in enumerate(mask) if special == 0]
            if len(content_positions) != len(chunk):
                raise ValueError("TOKEN_WINDOW_ALIGNMENT_INVALID")
            center = (len(chunk) - 1) / 2
            for local, model_position in enumerate(content_positions):
                absolute = start + local
                candidates[absolute].append(
                    (
                        abs(local - center),
                        window_index,
                        local,
                        np.asarray(states[model_position], dtype=np.float64),
                    )
                )
        chosen = [min(candidates[index], key=lambda item: (item[0], item[1])) for index in range(len(ids))]
        matrix = np.asarray([item[3] for item in chosen], dtype=np.float64)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        if not np.isfinite(matrix).all() or np.any(norms < 1e-12):
            raise ValueError("TOKEN_VECTOR_INVALID")
        matrix = np.asarray(matrix / norms, dtype="<f4")
        return (
            ids,
            tokens,
            offsets,
            matrix,
            [
                (item[1], item[2], len(candidates[index]) > 1)
                for index, item in enumerate(chosen)
            ],
        )


def compile_source(
    source: SourceEnvelope,
    encoder: TokenEncoder,
    *,
    maximum_executable_tokens: int = 32,
) -> tuple[CompiledSourceArtifact, bytes]:
    source.text.encode("utf-8", errors="strict")
    sentences: list[SentenceAnchor] = []
    tokens: list[TokenAnchor] = []
    vectors: list[np.ndarray] = []
    token_cursor = 0
    for sentence_index, (start, end, text) in enumerate(segment(source.text)):
        encoded = encoder.encode(text)
        if len(encoded) == 4:
            ids, pieces, offsets, matrix = encoded
            owners = [(sentence_index, index, False) for index in range(len(ids))]
        else:
            ids, pieces, offsets, matrix, owners = encoded
        sentence_id = digest(
            (source.source_id, start, end, text), "moth/sentence-anchor/1"
        )
        executable = len(ids) <= maximum_executable_tokens
        row_start = token_cursor
        for local, (token_id, piece, (left, right), vector, owner) in enumerate(
            zip(ids, pieces, offsets, matrix, owners, strict=True)
        ):
            absolute_left, absolute_right = start + left, start + right
            token_anchor_id = digest(
                (sentence_id, local, token_id, absolute_left, absolute_right),
                "moth/token-anchor/1",
            )
            tokens.append(
                TokenAnchor(
                    token_anchor_id,
                    sentence_id,
                    token_id,
                    piece,
                    absolute_left,
                    absolute_right,
                    byte_offset(source.text, absolute_left),
                    byte_offset(source.text, absolute_right),
                    token_cursor,
                    owner[0],
                    owner[1],
                    owner[2],
                    token_cursor,
                )
            )
            vectors.append(vector)
            token_cursor += 1
        sentences.append(
            SentenceAnchor(
                sentence_id,
                source.source_id,
                start,
                end,
                byte_offset(source.text, start),
                byte_offset(source.text, end),
                text,
                row_start,
                token_cursor,
                executable,
                None if executable else "sentence_too_long",
            )
        )
    width = int(encoder.width)
    blob = (
        np.asarray(vectors, dtype="<f4").reshape((-1, width)).tobytes(order="C")
        if vectors
        else b""
    )
    base = CompiledSourceArtifact(
        "",
        source,
        encoder.root_sha256,
        tuple(sentences),
        tuple(tokens),
        content_sha256(blob),
        len(vectors),
        width,
    )
    return replace(
        base,
        artifact_sha256=digest(
            {key: value for key, value in base.__dict__.items()} if hasattr(base, "__dict__") else (
                source,
                encoder.root_sha256,
                tuple(sentences),
                tuple(tokens),
                content_sha256(blob),
                len(vectors),
                width,
            ),
            "moth/compiled-source/1",
        ),
    ), blob
