"""Frozen request-time relation head and feature construction for SBQ-1."""

from __future__ import annotations

import math
import re
from dataclasses import replace

import numpy as np

from .compiler import MiniLMEncoder, pool_vector, relation_geometry
from .contracts import (
    ProjectionHeadManifest,
    SBQCase,
    SBQFieldArtifacts,
    bytes_digest,
    digest,
)

RELATIONS = ("same_meaning", "entails", "contradicts", "unrelated")
SEED = 20260818
_NUMBER = re.compile(r"\b(\d+)\b")
_OPPOSITES = (
    (" enabled", " disabled"), (" active", " inactive"),
    (" open", " closed"), (" locked", " unlocked"),
    (" approved", " rejected"), (" intact", " broken"),
)


def normalized(text: str) -> str:
    return " ".join(text.casefold().strip().rstrip(".!?").split())


def exact_relation(subject: str, object_: str) -> str | None:
    left, right = normalized(subject), normalized(object_)
    if left == right:
        return "same_meaning"
    if left.replace(" not ", " ") == right or right.replace(" not ", " ") == left:
        return "contradicts"
    for positive, negative in _OPPOSITES:
        if left.replace(positive, negative) == right or right.replace(positive, negative) == left:
            return "contradicts"
    left_numbers, right_numbers = _NUMBER.findall(left), _NUMBER.findall(right)
    if len(left_numbers) == len(right_numbers) == 1:
        first, second = int(left_numbers[0]), int(right_numbers[0])
        if first >= second and any(term in right for term in ("at least", "more than", "one")):
            return "entails"
    return None


def _gelu(value: np.ndarray) -> np.ndarray:
    return 0.5 * value * (1.0 + np.tanh(math.sqrt(2.0 / math.pi) * (value + 0.044715 * value**3)))


def _layer_norm(value: np.ndarray, weight: np.ndarray, bias: np.ndarray) -> np.ndarray:
    mean = value.mean(axis=-1, keepdims=True)
    variance = ((value - mean) ** 2).mean(axis=-1, keepdims=True)
    return (value - mean) / np.sqrt(variance + 1e-5) * weight + bias


class FrozenHead:
    """Numpy inference surface for the sealed PyTorch head."""

    def __init__(self, manifest: ProjectionHeadManifest, arrays: tuple[np.ndarray, ...]):
        self.manifest = manifest
        self.norm_weight, self.norm_bias, self.in_weight, self.in_bias, self.out_weight, self.out_bias = arrays
        if bytes_digest(self.to_bytes()) != manifest.weights_sha256:
            raise ValueError("SBQ_HEAD_WEIGHT_HASH_MISMATCH")

    def logits(self, features: np.ndarray) -> np.ndarray:
        value = np.asarray(features, dtype=np.float64)
        hidden = _gelu(_layer_norm(value, self.norm_weight, self.norm_bias) @ self.in_weight.T + self.in_bias)
        return hidden @ self.out_weight.T + self.out_bias

    def probabilities(self, features: np.ndarray) -> np.ndarray:
        logits = self.logits(features) / self.manifest.temperature
        logits -= logits.max(axis=-1, keepdims=True)
        values = np.exp(logits)
        return values / values.sum(axis=-1, keepdims=True)

    def to_bytes(self) -> bytes:
        return b"".join(np.asarray(item, dtype="<f4").tobytes() for item in (
            self.norm_weight, self.norm_bias, self.in_weight, self.in_bias,
            self.out_weight, self.out_bias,
        ))

    @classmethod
    def from_bytes(cls, manifest: ProjectionHeadManifest, blob: bytes) -> FrozenHead:
        d, h, k = manifest.feature_dimension, manifest.hidden_dimension, len(manifest.relations)
        sizes = (d, d, h * d, h, k * h, k)
        values = np.frombuffer(blob, dtype="<f4")
        if len(values) != sum(sizes):
            raise ValueError("SBQ_HEAD_WEIGHT_SHAPE_MISMATCH")
        cursor, arrays = 0, []
        for size, shape in zip(sizes, ((d,), (d,), (h, d), (h,), (k, h), (k,)), strict=True):
            arrays.append(values[cursor:cursor + size].reshape(shape).astype(np.float64))
            cursor += size
        return cls(manifest, tuple(arrays))


def text_artifact(text: str, encoder: MiniLMEncoder) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    ids, _ = encoder.tokenize(text)
    if not ids or len(ids) > 254:
        raise ValueError("SBQ_TEXT_TOKEN_LIMIT")
    token = encoder.encode_token_windows(ids, ((0, len(ids)),))[0]
    norms = np.linalg.norm(token.astype(np.float64), axis=1, keepdims=True)
    token = np.asarray(token / norms, dtype="<f4")
    sentence = pool_vector(token)
    g, a = relation_geometry(token)
    return token, sentence, g, a


def _alignment(left: tuple[np.ndarray, ...], right: tuple[np.ndarray, ...]) -> np.ndarray:
    lh, _lv, lg, la = left
    rh, _rv, rg, ra = right
    cross = lh.astype(np.float64) @ rh.astype(np.float64).T
    best_l, best_r = cross.max(axis=1), cross.max(axis=0)
    def offdiag(value: np.ndarray) -> np.ndarray:
        return value[~np.eye(len(value), dtype=bool)] if len(value) > 1 else value.reshape(-1)
    def entropy(value: np.ndarray) -> float:
        data = value.astype(np.float64)
        return float(np.mean(-np.sum(data * np.log(np.maximum(data, 1e-12)), axis=1)))
    return np.asarray((
        cross.mean(), cross.max(), cross.min(), best_l.mean(), best_r.mean(),
        min(best_l.min(), best_r.min()), offdiag(lg).mean(), offdiag(rg).mean(),
        offdiag(lg).std(), offdiag(rg).std(), entropy(la), entropy(ra),
    ), dtype=np.float64)


def feature_vector(
    left: tuple[np.ndarray, ...], right: tuple[np.ndarray, ...], question: np.ndarray
) -> np.ndarray:
    lv, rv = left[1].astype(np.float64), right[1].astype(np.float64)
    combined = lv + rv
    combined /= np.linalg.norm(combined)
    q = np.asarray(question, dtype=np.float64)
    base = np.concatenate((lv * rv, np.abs(lv - rv), rv - lv, q * combined))
    return np.concatenate((base, _alignment(left, right))).astype(np.float64)


def field_sentence_artifacts(artifacts: SBQFieldArtifacts) -> dict[str, tuple[np.ndarray, ...]]:
    field = artifacts.field
    token = np.frombuffer(artifacts.token_vectors, dtype="<f4").reshape(-1, 384)
    sentence = np.frombuffer(artifacts.sentence_vectors, dtype="<f4").reshape(-1, 384)
    g_rows = np.frombuffer(artifacts.token_relations, dtype="<f4")
    a_rows = np.frombuffer(artifacts.attention_cache, dtype="<f4")
    by_token = {item.token_anchor_id: token[item.vector_row] for item in field.tokens}
    geometry = {item.sentence_id: item for item in artifacts.geometry}
    result = {}
    for item in field.sentences:
        meta = geometry[item.sentence_id]
        count = meta.token_count
        h = np.asarray([by_token[key] for key in item.token_anchor_ids], dtype="<f4")
        start, end = meta.relation_start, meta.relation_start + meta.relation_count
        result[item.sentence_id] = (
            h, sentence[item.vector_row], g_rows[start:end].reshape(count, count),
            a_rows[start:end].reshape(count, count),
        )
    return result


def train_head(
    training: tuple[SBQCase, ...],
    calibration: tuple[SBQCase, ...],
    encoder: MiniLMEncoder,
) -> tuple[FrozenHead, dict[str, float]]:
    import torch

    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    cache: dict[str, tuple[np.ndarray, ...]] = {}
    q_cache: dict[str, np.ndarray] = {}
    def matrix(cases: tuple[SBQCase, ...]) -> tuple[np.ndarray, np.ndarray]:
        rows, labels = [], []
        for case in cases:
            cache.setdefault(case.subject_text, text_artifact(case.subject_text, encoder))
            cache.setdefault(case.object_text, text_artifact(case.object_text, encoder))
            if case.question not in q_cache:
                q_cache[case.question] = encoder.encode_sentences([case.question])[0]
            rows.append(feature_vector(cache[case.subject_text], cache[case.object_text], q_cache[case.question]))
            labels.append(RELATIONS.index(case.expected_relation))
        return np.asarray(rows, dtype=np.float32), np.asarray(labels, dtype=np.int64)
    train_x, train_y = matrix(training)
    cal_x, cal_y = matrix(calibration)
    d, h = train_x.shape[1], 256
    model = torch.nn.Sequential(
        torch.nn.LayerNorm(d), torch.nn.Linear(d, h), torch.nn.GELU(), torch.nn.Linear(h, 4)
    ).cpu()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    generator = torch.Generator().manual_seed(SEED)
    best_loss, best_epoch, best_state = float("inf"), 0, None
    tx, ty = torch.from_numpy(train_x), torch.from_numpy(train_y)
    cx, cy = torch.from_numpy(cal_x), torch.from_numpy(cal_y)
    for epoch in range(1, 201):
        model.train()
        order = torch.randperm(len(tx), generator=generator)
        for start in range(0, len(order), 64):
            batch = order[start:start + 64]
            optimizer.zero_grad()
            loss = torch.nn.functional.cross_entropy(model(tx[batch]), ty[batch])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            loss = float(torch.nn.functional.cross_entropy(model(cx), cy))
        if loss < best_loss:
            best_loss, best_epoch = loss, epoch
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
    assert best_state is not None
    model.load_state_dict(best_state)
    state = model.state_dict()
    arrays = tuple(state[key].cpu().numpy().astype(np.float64) for key in (
        "0.weight", "0.bias", "1.weight", "1.bias", "3.weight", "3.bias"
    ))
    provisional = ProjectionHeadManifest(
        "", RELATIONS, d, h, SEED, digest(training), digest(calibration), "", 1.0, 0.5
    )
    blob = b"".join(np.asarray(item, dtype="<f4").tobytes() for item in arrays)
    provisional = replace(provisional, weights_sha256=bytes_digest(blob))
    raw_head = FrozenHead(provisional, arrays)
    logits = raw_head.logits(cal_x)
    choices = []
    for temperature in (0.25, 0.5, 1.0, 2.0, 4.0):
        shifted = logits / temperature
        shifted -= shifted.max(axis=1, keepdims=True)
        probability = np.exp(shifted); probability /= probability.sum(axis=1, keepdims=True)
        selected, confidence = probability.argmax(axis=1), probability.max(axis=1)
        for threshold in np.arange(0.5, 0.951, 0.05):
            accepted = confidence >= threshold
            precision = float(np.mean(selected[accepted] == cal_y[accepted])) if accepted.any() else 0.0
            coverage = float(np.mean(accepted))
            if precision == 1.0:
                choices.append((coverage, threshold, -temperature, temperature))
    temperature, threshold = (1.0, 0.95) if not choices else (max(choices)[3], max(choices)[1])
    manifest = replace(provisional, temperature=float(temperature), threshold=float(threshold))
    manifest = replace(manifest, manifest_sha256=digest(("sbq-head/1", manifest.payload())))
    return FrozenHead(manifest, arrays), {"best_epoch": best_epoch, "calibration_loss": best_loss}
