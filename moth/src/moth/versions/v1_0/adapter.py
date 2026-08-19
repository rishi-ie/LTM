"""Moth 1.0 remains the existing runtime, without a behavior fork."""

from __future__ import annotations

from pathlib import Path

from moth.runtime import MothRuntime


def create(workspace: str | Path, **_configuration) -> MothRuntime:
    return MothRuntime(workspace)
