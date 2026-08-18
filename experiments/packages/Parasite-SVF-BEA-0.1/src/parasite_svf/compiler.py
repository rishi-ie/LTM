"""Deterministic bounded MiniLM compiler for the SVF experiment."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

import numpy as np

from .contracts import (
    SBQFieldArtifacts,
    SemanticVectorField,
    SemanticVectorRoot,
    SentenceAnchor,
    SentenceGeometry,
    SourceEnvelope,
    SourceRecord,
    TokenAnchor,
    WindowRecord,
    bytes_digest,
    digest,
)

TERMINATOR = re.compile(r"[.!?](?=\s|$)")


def byte_offsets(text: str) -> tuple[int, ...]:
    values = [0]
    total = 0
    for character in text:
        total += len(character.encode("utf-8"))
        values.append(total)
    return tuple(values)


def sentence_spans(text: str) -> tuple[tuple[int, int], ...]:
    """Frozen sentence-segmentation/1 with Markdown fence awareness."""
    spans: list[tuple[int, int]] = []
    start = 0
    cursor = 0
    fenced = False
    length = len(text)
    while cursor < length:
        if text.startswith("```", cursor):
            fenced = not fenced
            cursor += 3
            continue
        paragraph = not fenced and text.startswith("\n\n", cursor)
        terminal = not fenced and bool(TERMINATOR.match(text, cursor))
        if paragraph or terminal:
            end = cursor + (1 if terminal else 0)
            left, right = start, end
            while left < right and text[left].isspace():
                left += 1
            while right > left and text[right - 1].isspace():
                right -= 1
            if left < right:
                spans.append((left, right))
            if terminal:
                start = end
            else:
                while cursor < length and text[cursor] == "\n":
                    cursor += 1
                start = cursor
                continue
        cursor += 1
    left, right = start, length
    while left < right and text[left].isspace():
        left += 1
    while right > left and text[right - 1].isspace():
        right -= 1
    if left < right:
        spans.append((left, right))
    return tuple(spans)


def windows(token_count: int, width: int = 254, stride: int = 192) -> tuple[tuple[int, int], ...]:
    if token_count <= 0:
        return ()
    rows = []
    start = 0
    while start < token_count:
        end = min(start + width, token_count)
        rows.append((start, end))
        if end == token_count:
            break
        start += stride
    return tuple(rows)


def owner_window(index: int, rows: tuple[tuple[int, int], ...]) -> int:
    eligible = []
    for row, (start, end) in enumerate(rows):
        if start <= index < end:
            balance = min(index - start, end - index - 1)
            eligible.append((-balance, start, index - start, row))
    if not eligible:
        raise ValueError("SVF_TOKEN_WINDOW_GAP")
    return min(eligible)[3]


class MiniLMEncoder:
    def __init__(self, model_path: str | Path):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        self.model_path = Path(model_path).resolve()
        self.tokenizer = AutoTokenizer.from_pretrained(str(self.model_path), use_fast=True)
        self.model = AutoModel.from_pretrained(str(self.model_path)).to("cpu")
        self.model.eval()

    def tokenize(self, text: str) -> tuple[list[int], list[tuple[int, int]]]:
        encoded = self.tokenizer(
            text,
            add_special_tokens=False,
            return_offsets_mapping=True,
            truncation=False,
        )
        return list(encoded["input_ids"]), [tuple(item) for item in encoded["offset_mapping"]]

    def encode_token_windows(
        self, token_ids: list[int], rows: tuple[tuple[int, int], ...]
    ) -> list[np.ndarray]:
        values = []
        for start, end in rows:
            source_ids = token_ids[start:end]
            if self.tokenizer.cls_token_id is None or self.tokenizer.sep_token_id is None:
                raise ValueError("SVF_SPECIAL_TOKEN_POLICY_INVALID")
            ids = [self.tokenizer.cls_token_id, *source_ids, self.tokenizer.sep_token_id]
            tensor = self.torch.tensor([ids], dtype=self.torch.long)
            mask = self.torch.ones_like(tensor)
            with self.torch.no_grad():
                result = self.model(
                    input_ids=tensor,
                    attention_mask=mask,
                    output_attentions=False,
                    output_hidden_states=False,
                    return_dict=True,
                ).last_hidden_state[0]
            special = self.tokenizer.num_special_tokens_to_add(pair=False)
            if special != 2 or result.shape[0] != len(source_ids) + 2:
                raise ValueError("SVF_SPECIAL_TOKEN_POLICY_INVALID")
            array = result[1 : len(source_ids) + 1].detach().cpu().numpy().astype("<f4")
            if array.shape != (len(source_ids), 384) or not np.isfinite(array).all():
                raise ValueError("SVF_TOKEN_VECTOR_INVALID")
            values.append(array)
        return values

    def encode_sentences(self, texts: list[str]) -> np.ndarray:
        encoded = self.tokenizer(
            texts,
            padding=True,
            truncation=False,
            return_special_tokens_mask=True,
            return_tensors="pt",
        )
        if encoded["input_ids"].shape[1] > 256:
            raise ValueError("SVF_EXEMPLAR_TOKEN_LIMIT_INVALID")
        special = encoded.pop("special_tokens_mask")
        with self.torch.no_grad():
            state = self.model(**encoded, return_dict=True).last_hidden_state
        values = state.detach().cpu().numpy().astype("<f4")
        keep = ((encoded["attention_mask"] == 1) & (special == 0)).cpu().numpy()
        pooled = []
        for row in range(len(texts)):
            token_values = values[row][keep[row]]
            if not len(token_values):
                raise ValueError("SVF_EXEMPLAR_TOKEN_LIMIT_INVALID")
            pooled.append(_normalize_rows(token_values).mean(axis=0))
        return _normalize_rows(np.asarray(pooled, dtype="<f4")).astype(np.float64)


def _normalize_rows(value: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(value.astype(np.float64), axis=1, keepdims=True)
    if np.any(norms <= 1e-8) or not np.isfinite(value).all():
        raise ValueError("SVF_VECTOR_NORM_INVALID")
    return np.asarray(value / norms, dtype="<f4")


def pool_vector(rows: np.ndarray) -> np.ndarray:
    """Canonical pooling/2: ordered f64 accumulation, one final f32 cast."""
    values = np.asarray(rows, dtype=np.float64)
    if values.ndim != 2 or not len(values) or not np.isfinite(values).all():
        raise ValueError("SVF_POOL_INPUT_INVALID")
    mean = np.add.reduce(values, axis=0, dtype=np.float64) / float(len(values))
    norm = float(np.linalg.norm(mean))
    if not np.isfinite(norm) or norm <= 1e-8:
        raise ValueError("SVF_VECTOR_NORM_INVALID")
    return np.asarray(mean / norm, dtype="<f4")


def relation_geometry(rows: np.ndarray, temperature: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """Return canonical ontology-neutral G and A matrices."""
    values = np.asarray(rows, dtype=np.float64)
    norms = np.linalg.norm(values, axis=1, keepdims=True)
    if np.any(norms <= 1e-8) or not np.isfinite(values).all():
        raise ValueError("SVF_RELATION_INPUT_INVALID")
    unit = values / norms
    cosine = unit @ unit.T
    cosine = (cosine + cosine.T) / 2.0
    logits = cosine / float(temperature)
    logits -= logits.max(axis=1, keepdims=True)
    attention = np.exp(logits)
    attention /= attention.sum(axis=1, keepdims=True)
    return np.asarray(cosine, dtype="<f4"), np.asarray(attention, dtype="<f4")


def compile_field(
    envelopes: Iterable[SourceEnvelope],
    root: SemanticVectorRoot,
    *,
    encoder: MiniLMEncoder,
    parent_sha256: str | None = None,
) -> tuple[SemanticVectorField, bytes, bytes, dict[str, object]]:
    root.validate()
    sources = tuple(sorted(envelopes, key=lambda item: item.source_id))
    if not sources or len(sources) > root.maximum_documents:
        raise ValueError("SVF_DOCUMENT_LIMIT_EXCEEDED")
    if len({item.source_id for item in sources}) != len(sources):
        raise ValueError("SVF_DUPLICATE_SOURCE_ID")

    source_records: list[SourceRecord] = []
    window_records: list[WindowRecord] = []
    token_anchors: list[TokenAnchor] = []
    sentence_anchors: list[SentenceAnchor] = []
    token_vectors: list[np.ndarray] = []
    sentence_vectors: list[np.ndarray] = []
    overlap_count = 0

    for source in sources:
        try:
            text = source.source_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("SVF_SOURCE_UTF8_INVALID") from exc
        offsets = byte_offsets(text)
        spans = sentence_spans(text)
        token_ids, token_offsets = encoder.tokenize(text)
        if not token_ids:
            raise ValueError("SVF_SOURCE_EMPTY_TOKENS")
        rows = windows(token_count=len(token_ids))
        encoded_windows = encoder.encode_token_windows(token_ids, rows)
        window_ids = []
        for start, end in rows:
            char_start = token_offsets[start][0]
            char_end = token_offsets[end - 1][1]
            window_id = digest(("svf-window/1", source.source_sha256, start, end))
            window_ids.append(window_id)
            window_records.append(
                WindowRecord(
                    window_id,
                    source.source_id,
                    start,
                    end,
                    char_start,
                    char_end,
                    offsets[char_start],
                    offsets[char_end],
                )
            )

        source_token_ids = []
        source_token_vectors: list[np.ndarray] = []
        for index, (token_id, (char_start, char_end)) in enumerate(
            zip(token_ids, token_offsets, strict=True)
        ):
            owner = owner_window(index, rows)
            containing = sum(start <= index < end for start, end in rows)
            overlap = containing > 1
            overlap_count += int(overlap)
            vector = encoded_windows[owner][index - rows[owner][0]]
            vector = _normalize_rows(vector.reshape(1, -1))[0]
            anchor_id = digest(("svf-token/1", source.source_sha256, index, token_id, char_start, char_end))
            source_token_ids.append(anchor_id)
            source_token_vectors.append(vector)
            token_anchors.append(
                TokenAnchor(
                    anchor_id,
                    source.source_id,
                    int(token_id),
                    char_start,
                    char_end,
                    offsets[char_start],
                    offsets[char_end],
                    index,
                    window_ids[owner],
                    index - rows[owner][0],
                    overlap,
                    len(token_vectors),
                )
            )
            token_vectors.append(vector)

        for char_start, char_end in spans:
            members = [
                index
                for index, (left, right) in enumerate(token_offsets)
                if left < char_end and right > char_start
            ]
            if not members:
                raise ValueError("SVF_SENTENCE_EMPTY_TOKENS")
            pooled = pool_vector(np.asarray([source_token_vectors[index] for index in members]))
            sentence_text = text[char_start:char_end]
            sentence_id = digest(("svf-sentence/1", source.source_sha256, char_start, char_end))
            sentence_anchors.append(
                SentenceAnchor(
                    sentence_id,
                    source.source_id,
                    char_start,
                    char_end,
                    offsets[char_start],
                    offsets[char_end],
                    sentence_text,
                    tuple(source_token_ids[index] for index in members),
                    len(sentence_vectors),
                    source.source_group,
                    source.authority,
                    source.reality_id,
                    source.scope_id,
                    source.valid_from,
                    source.valid_to,
                    hashlib.sha256(" ".join(sentence_text.casefold().split()).encode()).hexdigest(),
                )
            )
            sentence_vectors.append(pooled)

        source_records.append(
            SourceRecord(
                source.source_id,
                source.source_sha256,
                source.envelope_sha256,
                source.source_group,
                source.authority,
                source.reality_id,
                source.scope_id,
                source.valid_from,
                source.valid_to,
                source.media_type,
            )
        )

    if len(sentence_anchors) > root.maximum_sentences:
        raise ValueError("SVF_SENTENCE_LIMIT_EXCEEDED")
    token_array = np.asarray(token_vectors, dtype="<f4")
    sentence_array = np.asarray(sentence_vectors, dtype="<f4")
    token_blob = token_array.tobytes(order="C")
    sentence_blob = sentence_array.tobytes(order="C")
    report = {
        "schema": "svf-compilation-report/1",
        "source_count": len(source_records),
        "window_count": len(window_records),
        "token_count": len(token_anchors),
        "sentence_count": len(sentence_anchors),
        "overlap_token_count": overlap_count,
        "token_vectors_sha256": bytes_digest(token_blob),
        "sentence_vectors_sha256": bytes_digest(sentence_blob),
        "root_sha256": root.sha256,
        "disposition": "compiled",
    }
    field = SemanticVectorField(
        "",
        root.sha256,
        parent_sha256,
        tuple(source_records),
        tuple(window_records),
        tuple(token_anchors),
        tuple(sentence_anchors),
        report["token_vectors_sha256"],
        report["sentence_vectors_sha256"],
        len(token_anchors),
        len(sentence_anchors),
        digest(report),
    )
    field = replace(field, generation_sha256=digest(("svf-field/1", field.payload())))
    return field, token_blob, sentence_blob, report


def compile_field_sbq(
    envelopes: Iterable[SourceEnvelope],
    root: SemanticVectorRoot,
    *,
    encoder: MiniLMEncoder,
    parent_sha256: str | None = None,
) -> tuple[SBQFieldArtifacts, dict[str, object]]:
    """Compile H/G/A/v while retaining the historical field representation."""
    field, token_blob, sentence_blob, report = compile_field(
        envelopes, root, encoder=encoder, parent_sha256=parent_sha256
    )
    token_rows = np.frombuffer(token_blob, dtype="<f4").reshape(-1, root.encoder_dimension)
    by_id = {item.token_anchor_id: token_rows[item.vector_row] for item in field.tokens}
    geometry, relations, attentions = [], [], []
    token_cursor = relation_cursor = 0
    for sentence in field.sentences:
        rows = np.asarray([by_id[item] for item in sentence.token_anchor_ids], dtype="<f4")
        g, a = relation_geometry(rows)
        geometry.append(SentenceGeometry(
            sentence.sentence_id, token_cursor, len(rows), relation_cursor, g.size
        ))
        relations.append(g.reshape(-1))
        attentions.append(a.reshape(-1))
        token_cursor += len(rows)
        relation_cursor += g.size
    g_blob = np.concatenate(relations).astype("<f4").tobytes() if relations else b""
    a_blob = np.concatenate(attentions).astype("<f4").tobytes() if attentions else b""
    artifacts = SBQFieldArtifacts(
        field, tuple(geometry), token_blob, sentence_blob, g_blob, a_blob
    )
    expanded = {
        **report,
        "schema": "sbq-compilation-report/1",
        "pooling_revision": "ordered-f64-normalize-f32/2",
        "relation_revision": "token-cosine-row-softmax/1",
        "token_relations_sha256": bytes_digest(g_blob),
        "attention_cache_sha256": bytes_digest(a_blob),
        "artifacts_sha256": artifacts.sha256,
    }
    return artifacts, expanded
