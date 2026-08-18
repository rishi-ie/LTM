from __future__ import annotations

import numpy as np

from parasite_svf.odq import CONCEPTS
from parasite_svf.rdfq import ANCHOR_COUNT, _anchor_rows, dimension_separation
from parasite_svf.rdfq_verify import verify_anchor_separation


def test_registered_anchor_arithmetic_and_disjoint_ids():
    rows = _anchor_rows()
    assert ANCHOR_COUNT == 1152
    assert len(rows) == ANCHOR_COUNT
    assert len({item["anchor_id"] for item in rows}) == ANCHOR_COUNT


def test_anchor_failure_is_independently_reconstructed():
    rows = _anchor_rows()
    vectors = np.zeros((len(rows), 384), dtype="<f4")
    for index in range(len(rows)):
        vectors[index, index % 3] = 1.0
    proposed = []
    for aliases in CONCEPTS:
        _dimension, metrics = dimension_separation(rows, vectors, aliases[0])
        proposed.append(metrics)
    verification = verify_anchor_separation(rows, vectors.tobytes(), tuple(proposed))
    assert verification["verified"]
    assert len(verification["reconstructed"]) == 12
