from pathlib import Path

import pytest

from moth.dimensions import load_dimension, validate_dimension


def test_bundled_dimensions_validate():
    root = Path(__file__).resolve().parents[1]
    for path in (root / "config" / "dimensions").glob("*.json"):
        validate_dimension(load_dimension(path))


def test_bad_incompatibility_is_rejected():
    root = Path(__file__).resolve().parents[1]
    value = load_dimension(root / "config" / "dimensions" / "software-review-v1.json")
    value["incompatibilities"] = [["passes", "satisfies"]]
    with pytest.raises(ValueError):
        validate_dimension(value)

