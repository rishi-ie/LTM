"""Independent RDFQ anchor reconstruction; no production scoring helper is called."""

from __future__ import annotations

import hashlib

import numpy as np

from .odq import CONCEPTS


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _normal(value: np.ndarray) -> np.ndarray:
    row = np.asarray(value, dtype=np.float64)
    norm = float(np.sqrt(np.add.reduce(row * row, dtype=np.float64)))
    if not np.isfinite(row).all() or norm <= 1e-8:
        raise ValueError("VERIFY_RDFQ_NONFINITE_AXIS")
    return row / norm


def verify_anchor_separation(
    rows: list[dict[str, str]], blob: bytes, proposed: tuple[dict[str, object], ...]
) -> dict[str, object]:
    if len(blob) != len(rows) * 384 * 4:
        raise ValueError("VERIFY_RDFQ_VECTOR_SHAPE")
    vectors = np.frombuffer(blob, dtype="<f4").reshape(len(rows), 384).astype(np.float64)
    reconstructed = []
    for aliases in CONCEPTS:
        dimension = aliases[0]
        selected = [(row, vectors[index]) for index, row in enumerate(rows) if row["family"] == "semantic" and row["dimension"] == dimension]
        groups = {kind: np.asarray([vector for row, vector in selected if row["kind"] == kind], dtype=np.float64) for kind in ("positive", "negative", "neutral")}
        if any(value.shape != (16, 384) for value in groups.values()):
            raise ValueError("VERIFY_RDFQ_ANCHOR_COUNT")
        positive = _normal(groups["positive"].mean(axis=0))
        negative = _normal(groups["negative"].mean(axis=0))
        axis = _normal(positive - negative)
        positive_floor = float((groups["positive"] @ axis).min())
        negative_floor = float((-(groups["negative"] @ axis)).min())
        neutral_ceiling = float(np.abs(groups["neutral"] @ axis).max())
        gap = min(positive_floor, negative_floor) - neutral_ceiling
        reconstructed.append({
            "dimension": dimension,
            "passed": bool(gap >= 1e-4),
            "correct_positive_floor": positive_floor,
            "correct_negative_floor": negative_floor,
            "neutral_confusion_ceiling": neutral_ceiling,
            "separation_gap": gap,
        })
    match = True
    for actual, expected in zip(reconstructed, proposed, strict=True):
        match &= actual["dimension"] == expected["dimension"]
        match &= actual["passed"] == expected["passed"]
        for key in ("correct_positive_floor", "correct_negative_floor", "neutral_confusion_ceiling", "separation_gap"):
            match &= abs(float(actual[key]) - float(expected[key])) <= 1e-10
    return {
        "schema": "rdfq-anchor-verification/1",
        "verified": bool(match),
        "maximum_allowed_difference": 1e-10,
        "vector_blob_sha256": _sha(blob),
        "reconstructed": reconstructed,
    }
