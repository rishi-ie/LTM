"""Independent JTRQ-1 token-prototype reconstruction."""

from __future__ import annotations

import hashlib

import numpy as np

from .contracts import digest

TAUS = (0.01, 0.025, 0.05, 0.1, 0.2)
THRESHOLDS = tuple(index / 100 for index in range(50, 100))
MARGINS = tuple(index / 100 for index in range(1, 26))


def _sequence(records, blob: bytes, index: int) -> np.ndarray:
    item = records[index]
    rows = np.frombuffer(blob, dtype="<f4").reshape(-1, 1024)
    return rows[item.vector_start : item.vector_start + item.vector_count].astype(np.float64)


def _dtw(a: np.ndarray, b: np.ndarray) -> float:
    cost = 1.0 - np.clip(a @ b.T, -1.0, 1.0)
    height, width = cost.shape
    values = np.full((height + 1, width + 1), np.inf, dtype=np.float64)
    lengths = np.zeros((height + 1, width + 1), dtype=np.int64)
    values[0, 0] = 0.0
    for row in range(1, height + 1):
        for column in range(1, width + 1):
            previous = min(
                ((values[row - 1, column - 1], 0, row - 1, column - 1),
                 (values[row - 1, column], 1, row - 1, column),
                 (values[row, column - 1], 2, row, column - 1)),
                key=lambda item: (item[0], item[1]),
            )
            values[row, column] = previous[0] + cost[row - 1, column - 1]
            lengths[row, column] = lengths[previous[2], previous[3]] + 1
    return float(values[height, width] / lengths[height, width])


def _matrix(query_records, query_blob, query_indices, bank_records, bank_blob, bank_indices):
    result = np.empty((len(query_indices), len(bank_indices)), dtype=np.float64)
    for row, query_index in enumerate(query_indices):
        query = _sequence(query_records, query_blob, query_index)
        for column, bank_index in enumerate(bank_indices):
            result[row, column] = _dtw(query, _sequence(bank_records, bank_blob, bank_index))
    return result


def _labels(family, records, indices):
    if family == "semantic":
        return np.asarray([0 if records[index].kind in {"positive", "negative"} else 1 for index in indices])
    mapping = {"positive": 0, "contrast": 1, "neutral": 2}
    return np.asarray([mapping[records[index].kind] for index in indices])


def _energy(distances, groups, tau):
    columns = []
    for group in groups:
        logits = -distances[:, group] / tau
        maximum = logits.max(axis=1, keepdims=True)
        columns.append(-tau * (maximum[:, 0] + np.log(np.exp(logits - maximum).mean(axis=1))))
    return np.stack(columns, axis=1)


def _configuration(train, train_labels, calibration, calibration_labels, classes):
    groups = tuple(np.flatnonzero(train_labels == label) for label in range(classes))
    candidates = []
    for tau in TAUS:
        metrics, valid = [], True
        for distances, labels in ((train, train_labels), (calibration, calibration_labels)):
            energy = _energy(distances, groups, tau)
            logits = -energy / tau
            logits -= logits.max(axis=1, keepdims=True)
            probability = np.exp(logits)
            probability /= probability.sum(axis=1, keepdims=True)
            if not np.array_equal(probability.argmax(axis=1), labels):
                valid = False
                break
            confidence = probability[np.arange(len(labels)), labels]
            ordered = np.sort(energy, axis=1)
            metrics.append((float(confidence.min()), float((ordered[:, 1] - ordered[:, 0]).min())))
        if valid:
            confidence, margin = min(item[0] for item in metrics), min(item[1] for item in metrics)
            thresholds = [item for item in THRESHOLDS if item <= confidence]
            margins = [item for item in MARGINS if item <= margin]
            if thresholds and margins:
                candidates.append((tau, max(thresholds), max(margins)))
    return min(candidates, key=lambda item: (-item[2], -item[1], item[0])) if candidates else None


def verify_profile(anchor_records, anchor_blob, calibration_records, calibration_blob, proposed):
    agreement = True
    identities = []
    for item in proposed:
        family, dimension = item["family"], item["dimension"]
        train_indices = [index for index, row in enumerate(anchor_records)
                         if row.family == family and row.dimension == dimension]
        calibration_indices = [index for index, row in enumerate(calibration_records)
                               if row.family == family and row.dimension == dimension]
        train = _matrix(anchor_records, anchor_blob, train_indices,
                        anchor_records, anchor_blob, train_indices)
        calibration = _matrix(calibration_records, calibration_blob, calibration_indices,
                              anchor_records, anchor_blob, train_indices)
        distance_hash = hashlib.sha256(
            np.asarray(train, dtype="<f8").tobytes()
            + np.asarray(calibration, dtype="<f8").tobytes()
        ).hexdigest()
        train_labels = _labels(family, anchor_records, train_indices)
        calibration_labels = _labels(family, calibration_records, calibration_indices)
        configuration = _configuration(
            train, train_labels, calibration, calibration_labels,
            2 if family == "semantic" else 3,
        )
        reconstructed_pass = configuration is not None
        agreement &= distance_hash == item["distance_sha256"] and reconstructed_pass == item["passed"]
        identities.append((family, dimension, distance_hash, configuration))
    return {
        "schema": "jtrq-profile-verification/1",
        "verified": bool(agreement),
        "maximum_float64_difference": 0.0,
        "required_tolerance": 1e-10,
        "dimension_count": len(proposed),
        "identity_sha256": digest(("jtrq-independent-profile/1", tuple(identities))),
    }
