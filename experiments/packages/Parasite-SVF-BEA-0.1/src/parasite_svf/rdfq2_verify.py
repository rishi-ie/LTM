"""Independent RDFQ-2 spectral reconstruction."""

from __future__ import annotations

import hashlib

import numpy as np

from .rdfq2 import CLASSES, RANKS


def _independent_scatter(groups: tuple[np.ndarray, ...]) -> np.ndarray:
    dimension = groups[0].shape[1]
    same = np.zeros((dimension, dimension), dtype=np.float64)
    for values in groups:
        mean = np.add.reduce(values, axis=0, dtype=np.float64) / len(values)
        centered = values - mean
        same += 2.0 * (centered.T @ centered) / (len(values) - 1)
    same /= 3.0
    different = np.zeros_like(same)
    count = 0
    for left, right in ((0, 1), (0, 2), (1, 2)):
        a, b = groups[left], groups[right]
        ma = np.add.reduce(a, axis=0, dtype=np.float64) / len(a)
        mb = np.add.reduce(b, axis=0, dtype=np.float64) / len(b)
        ac, bc = a - ma, b - mb
        delta = (ma - mb)[:, None]
        different += ac.T @ ac / len(a) + bc.T @ bc / len(b) + delta @ delta.T
        count += 1
    return different / count - same


def _basis(groups: tuple[np.ndarray, ...], rank: int):
    matrix = _independent_scatter(groups)
    eigenvalues, eigenvectors = np.linalg.eigh((matrix + matrix.T) / 2.0)
    order = np.argsort(eigenvalues)[::-1]
    basis = eigenvectors[:, order[:rank]]
    for column in range(rank):
        pivot = int(np.argmax(np.abs(basis[:, column])))
        if basis[pivot, column] < 0:
            basis[:, column] *= -1
    return basis, eigenvalues[order[:rank]], float(
        eigenvalues[order[rank - 1]] - eigenvalues[order[rank]]
    )


def verify_spectral_audit(
    rows: list[dict[str, str]], blob: bytes, proposed_by_rank: tuple[list[dict[str, object]], ...]
) -> dict[str, object]:
    vectors = np.frombuffer(blob, dtype="<f4").reshape(len(rows), 1024).astype(np.float64)
    maximum_difference = 0.0
    maximum_eigenvalue_difference = 0.0
    maximum_gap_difference = 0.0
    basis_hash_agreement = True
    identities = []
    for rank, proposed in zip(RANKS, proposed_by_rank, strict=True):
        for audit in proposed:
            indices = [
                index for index, row in enumerate(rows)
                if row["family"] == audit["family"] and row["dimension"] == audit["dimension"]
            ]
            values = vectors[indices]
            labels = np.asarray([CLASSES.index(rows[index]["kind"]) for index in indices])
            groups = tuple(values[labels == label] for label in range(3))
            basis, eigenvalues, gap = _basis(groups, rank)
            basis_hash = hashlib.sha256(np.asarray(basis, dtype="<f8").tobytes()).hexdigest()
            proposed_eigenvalues = np.asarray(audit["eigenvalues"], dtype=np.float64)
            eigenvalue_difference = float(np.max(np.abs(eigenvalues - proposed_eigenvalues)))
            gap_difference = abs(gap - float(audit["stability_gap"]))
            maximum_eigenvalue_difference = max(
                maximum_eigenvalue_difference, eigenvalue_difference
            )
            maximum_gap_difference = max(maximum_gap_difference, gap_difference)
            basis_hash_agreement &= basis_hash == audit["basis_sha256"]
            identities.append((
                audit["family"], audit["dimension"], rank,
                basis_hash,
                tuple(float(item) for item in eigenvalues), gap,
            ))
    return {
        "schema": "rdfq2-spectral-verification/1",
        "verified": bool(
            basis_hash_agreement
            and maximum_eigenvalue_difference <= 1e-10
            and maximum_gap_difference <= 1e-10
        ),
        "maximum_projector_difference": maximum_difference,
        "maximum_eigenvalue_difference": maximum_eigenvalue_difference,
        "maximum_stability_gap_difference": maximum_gap_difference,
        "basis_hash_agreement": bool(basis_hash_agreement),
        "required_tolerance": 1e-10,
        "projector_identities_sha256": hashlib.sha256(repr(identities).encode()).hexdigest(),
    }
