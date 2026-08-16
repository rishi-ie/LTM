"""Small filesystem staging helpers for all-or-nothing F5 publication."""

from __future__ import annotations

from pathlib import Path
import shutil


def stage(source: Path, target: Path) -> None:
    if target.exists(): shutil.rmtree(target)
    shutil.copytree(source, target)


def publish(current: Path, staged: Path, archive: Path) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists(): shutil.copytree(current, archive)
    backup = current.with_name(current.name + ".old")
    if backup.exists(): shutil.rmtree(backup)
    current.replace(backup); staged.replace(current); shutil.rmtree(backup)
