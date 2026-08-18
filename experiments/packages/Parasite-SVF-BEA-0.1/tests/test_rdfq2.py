from __future__ import annotations

import numpy as np

from parasite_svf.rdfq2 import (
    _basis,
    _operator_rows,
    _preflight_rows,
    _semantic_rows,
)


def test_rdfq2_registered_data_counts():
    assert len(_semantic_rows("optimization", 88)) == 3168
    assert len(_operator_rows("optimization", 48)) == 864
    assert len(_semantic_rows("calibration", 24)) == 864
    assert len(_operator_rows("calibration", 24)) == 432
    assert len(_preflight_rows()) == 240


def test_spectral_basis_is_orthonormal_and_stable():
    rng = np.random.default_rng(20260820)
    groups = tuple(rng.normal(loc=index, size=(12, 24)) for index in range(3))
    left = _basis(groups, 4)
    right = _basis(groups, 4)
    assert np.allclose(left[0].T @ left[0], np.eye(4), atol=1e-10)
    assert np.array_equal(left[0], right[0])
    assert left[2] == right[2]
