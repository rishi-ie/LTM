"""Compact learned proposal head over the shared MiniLM representation.

The head is intentionally a small, auditable nearest-centroid classifier. Its
weights are fitted only from the G2.20 training corpus and the runtime never
uses lexical rules to replace a rejected prediction; rejected proposals are
preserved as opaque source data.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


def _norm(row: list[float]) -> float:
    return math.sqrt(sum(v * v for v in row))


@dataclass(frozen=True, slots=True)
class ProposalHead:
    labels: tuple[str, ...]
    weights: tuple[tuple[float, ...], ...]
    bias: tuple[float, ...]
    threshold: float = 0.55

    @property
    def parameter_count(self) -> int:
        return sum(len(row) for row in self.weights) + len(self.bias)

    def predict(self, vector: tuple[float, ...]) -> tuple[str | None, float]:
        if not vector or not self.weights:
            return None, 0.0
        logits = [sum(a * b for a, b in zip(vector, row)) + self.bias[i] for i, row in enumerate(self.weights)]
        peak = max(logits)
        exp = [math.exp(max(-60.0, min(60.0, value - peak))) for value in logits]
        total = sum(exp) or 1.0
        index = max(range(len(logits)), key=logits.__getitem__)
        confidence = exp[index] / total
        label = self.labels[index]
        return (label, confidence) if confidence >= self.threshold else (None, confidence)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"labels": self.labels, "weights": self.weights, "bias": self.bias,
                                    "threshold": self.threshold, "parameter_count": self.parameter_count}, sort_keys=True, indent=2))

    @classmethod
    def load(cls, path: Path | None) -> ProposalHead | None:
        if path is None or not path.exists():
            return None
        data = json.loads(path.read_text())
        if "weights" in data:
            return cls(tuple(data["labels"]), tuple(tuple(float(v) for v in row) for row in data["weights"]), tuple(float(v) for v in data["bias"]), float(data.get("threshold", 0.55)))
        # Backward-compatible conversion for the earlier centroid artifact.
        centroids = tuple(tuple(float(v) for v in row) for row in data.get("centroids", []))
        return cls(tuple(data.get("labels", [])), centroids, tuple(0.0 for _ in centroids), float(data.get("threshold", 0.55)))


def fit(rows: list[tuple[tuple[float, ...], str]], threshold: float = 0.55) -> ProposalHead:
    import numpy as np

    labels = tuple(sorted({label for _, label in rows}))
    label_index = {label: index for index, label in enumerate(labels)}
    matrix = np.asarray([vector for vector, _ in rows], dtype=np.float64)
    targets = np.zeros((len(rows), len(labels)), dtype=np.float64)
    for index, (_, label) in enumerate(rows):
        targets[index, label_index[label]] = 1.0
    augmented = np.concatenate([matrix, np.ones((len(rows), 1))], axis=1)
    ridge = np.eye(augmented.shape[1], dtype=np.float64) * 1e-3
    ridge[-1, -1] = 0.0
    coefficients = np.linalg.solve(augmented.T @ augmented + ridge, augmented.T @ targets).T
    return ProposalHead(labels, tuple(tuple(float(v) for v in row[:-1]) for row in coefficients), tuple(float(row[-1]) for row in coefficients), threshold)


def fit_stream(batches, labels: tuple[str, ...], dimension: int, threshold: float = 0.15) -> ProposalHead:
    """Fit the same ridge one-vs-rest head without retaining 100k vectors."""
    import numpy as np

    xtx = np.zeros((dimension + 1, dimension + 1), dtype=np.float64)
    xty = np.zeros((dimension + 1, len(labels)), dtype=np.float64)
    index = {label: i for i, label in enumerate(labels)}
    rows = 0
    for vectors, batch_labels in batches:
        if not vectors:
            continue
        matrix = np.asarray(vectors, dtype=np.float64)
        augmented = np.concatenate([matrix, np.ones((len(vectors), 1))], axis=1)
        targets = np.zeros((len(vectors), len(labels)), dtype=np.float64)
        for row, label in enumerate(batch_labels):
            targets[row, index[label]] = 1.0
        xtx += augmented.T @ augmented
        xty += augmented.T @ targets
        rows += len(vectors)
    ridge = np.eye(dimension + 1, dtype=np.float64) * 1e-3
    ridge[-1, -1] = 0.0
    coefficients = np.linalg.solve(xtx + ridge, xty).T
    head = ProposalHead(labels, tuple(tuple(float(v) for v in row[:-1]) for row in coefficients), tuple(float(row[-1]) for row in coefficients), threshold)
    return head
