#!/usr/bin/env python3
"""Small, dependency-free integrity check for the pushable repository surface."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEMANTIC_IDS = {
    "SBQ-1", "ODQ-1", "ODQ-BEA-1", "RDFQ-1", "RDFQ-2", "JTRQ-1",
    "JTRQ-2", "ISLQ-1", "ISLQ-2", "ISLQ-3", "PRLQ-1",
}
LINK_RE = re.compile(r"\]\(([^)]+)\)")


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def check_registry(errors: list[str]) -> None:
    path = ROOT / "experiments/reports/registry.json"
    data = json.loads(path.read_text())
    rows = data["experiments"]
    ids = [row["experiment_id"] for row in rows]
    for duplicate in sorted({item for item in ids if ids.count(item) > 1}):
        fail(errors, f"duplicate experiment id: {duplicate}")
    by_id = {row["experiment_id"]: row for row in rows}
    missing = sorted(SEMANTIC_IDS - by_id.keys())
    for experiment_id in missing:
        fail(errors, f"missing Semantic-LTM registry entry: {experiment_id}")
    for row in rows:
        for field in ("package_path", "test_path", "config_path", "specification_path", "report_path"):
            value = row.get(field)
            if value and not (ROOT / value).exists():
                fail(errors, f"{row['experiment_id']} {field} missing: {value}")
        for value in row.get("input_paths", []):
            if not (ROOT / value).exists():
                fail(errors, f"{row['experiment_id']} input missing: {value}")
        evidence = row.get("evidence_manifest_path")
        if row["experiment_id"] in SEMANTIC_IDS:
            if not evidence or not (ROOT / evidence).exists():
                fail(errors, f"{row['experiment_id']} evidence manifest missing: {evidence}")


def check_evidence(errors: list[str]) -> None:
    registry = json.loads((ROOT / "experiments/reports/registry.json").read_text())
    for row in registry["experiments"]:
        manifest_name = row.get("evidence_manifest_path")
        if not manifest_name:
            continue
        manifest_path = ROOT / manifest_name
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("experiment_id") != row["experiment_id"]:
            fail(errors, f"evidence id mismatch: {manifest_path}")
        for retained in manifest.get("retained_files", []):
            path = ROOT / retained["path"]
            if not path.exists():
                fail(errors, f"retained evidence missing: {retained['path']}")
            elif digest(path) != retained["sha256"]:
                fail(errors, f"evidence hash mismatch: {retained['path']}")


def check_links(errors: list[str]) -> None:
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    untracked = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, text=True
    ).splitlines()
    paths = [ROOT / item for item in tracked + untracked if item.endswith(".md")]
    for path in paths:
        if not path.exists():
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative.startswith(("experiments/architecture-history/", "experiments/archive/")):
            continue
        if relative == "experiments/packages/Parasite-v0.2/README.md":
            continue
        for target in LINK_RE.findall(path.read_text(errors="replace")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            candidate = (path.parent / target.split("#", 1)[0]).resolve()
            if not candidate.exists():
                fail(errors, f"broken Markdown link: {path.relative_to(ROOT)} -> {target}")


def check_runtime_boundary(errors: list[str]) -> None:
    for path in (ROOT / "runtime").rglob("*.py"):
        text = path.read_text(errors="replace")
        if "parasite_svf" in text or "experiments/" in text or "experiments." in text:
            fail(errors, f"runtime imports experiment surface: {path.relative_to(ROOT)}")


def check_tracked_policy(errors: list[str]) -> None:
    tracked = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    forbidden = (".models/", ".venv", "workspaces/", "/var/", "/__pycache__/", ".pytest_cache/")
    binary = (".f32", ".safetensors", ".gguf", ".npz")
    for item in tracked:
        if any(token in item for token in forbidden) or item.endswith(binary):
            fail(errors, f"generated/local artifact is tracked: {item}")


def main() -> int:
    errors: list[str] = []
    check_registry(errors)
    check_evidence(errors)
    check_links(errors)
    check_runtime_boundary(errors)
    check_tracked_policy(errors)
    if errors:
        print("repository check failed:")
        print("\n".join(f"- {item}" for item in errors))
        return 1
    print("repository check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
