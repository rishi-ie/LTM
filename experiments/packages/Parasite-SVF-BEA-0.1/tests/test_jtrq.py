from __future__ import annotations

import numpy as np

from parasite_svf.contracts import canonical
from parasite_svf.jtrq import (
    TokenPrototypeSpan,
    _dtw,
    _preflight_rows,
    _role_rows,
    _semantic_rows,
)


def test_jtrq_registered_counts():
    assert len(_semantic_rows("anchors", 48)) == 1728
    assert len(_role_rows("anchors", 64)) == 1152
    assert len(_semantic_rows("calibration", 24)) == 864
    assert len(_role_rows("calibration", 24)) == 432
    assert len(_preflight_rows()) == 240
    assert {row["entity"] for row in _role_rows("anchors", 64)}.isdisjoint(
        {row["entity"] for row in _role_rows("calibration", 24)}
    )


def test_jtrq_dtw_is_deterministic_and_identity_is_zero():
    rows = np.eye(3, dtype=np.float64)
    left = _dtw(rows, rows)
    right = _dtw(rows, rows)
    assert left == right
    assert left[0] == 0.0
    assert left[1] == ((0, 0), (1, 1), (2, 2))


def test_jtrq_prototype_contract_is_canonicalizable():
    item = TokenPrototypeSpan("r", "semantic", "amber", "positive", 0, 1, (1,), "a" * 64)
    assert '"row_id":"r"' in canonical((item,))
