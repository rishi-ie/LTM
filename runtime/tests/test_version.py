from __future__ import annotations

import tomllib
from pathlib import Path

from parasite_v1 import __version__


def test_public_and_distribution_versions_match() -> None:
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    metadata = tomllib.loads(project.read_text(encoding="utf-8"))
    assert __version__ == metadata["project"]["version"] == "1.0.0a19"
