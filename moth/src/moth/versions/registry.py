"""Small explicit runtime registry; version selection is never inferred."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from moth.hashing import content_sha256, verify_seal

_ALIASES = {"1.0": "moth-runtime/1.0", "1.1": "moth-runtime/1.1"}


def _moth_root() -> Path:
    return Path(__file__).resolve().parents[3]


def list_runtime_versions() -> tuple[str, ...]:
    return tuple(_ALIASES.values())


def get_runtime_manifest(version: str) -> dict[str, Any]:
    runtime_id = _ALIASES.get(version, version)
    if runtime_id not in _ALIASES.values():
        raise ValueError("MOTH_RUNTIME_VERSION_UNKNOWN")
    filename = runtime_id.replace("moth-runtime/", "moth-") + ".json"
    value = json.loads((_moth_root() / "config" / "runtimes" / filename).read_text("utf-8"))
    verify_seal(value, "manifest_sha256", "moth/runtime-manifest/1")
    if value["runtime_id"] != runtime_id:
        raise ValueError("MOTH_RUNTIME_MANIFEST_ID_MISMATCH")
    return value


def verify_runtime_installation(version: str) -> dict[str, Any]:
    manifest = get_runtime_manifest(version)
    root = _moth_root()
    architecture = root / f"MOTH-ARCHITECTURE-{manifest['version']}.md"
    if not architecture.is_file() or content_sha256(architecture.read_bytes()) != manifest[
        "architecture_sha256"
    ]:
        raise ValueError("MOTH_RUNTIME_ARCHITECTURE_MISMATCH")
    if manifest["runtime_id"] == "moth-runtime/1.1":
        repository = root.parent
        parasite = repository / "runtime" / "config" / "root-v19.json"
        if content_sha256(parasite.read_bytes()) != manifest["parasite_v19_root_sha256"]:
            raise ValueError("MOTH_RUNTIME_PARASITE_ROOT_MISMATCH")
        dimension = json.loads(
            (root / "config/v1.1/dimensions/general-reasoning-v1.json").read_text("utf-8")
        )
        verify_seal(dimension, "dimension_sha256", "moth-grq/dimension/1")
        report = repository / "experiments/packages/Moth-GRQ-3/var/qualification-r1/report.json"
        if report.is_file() and content_sha256(report.read_bytes()) != manifest[
            "grq3_report_file_sha256"
        ]:
            raise ValueError("MOTH_RUNTIME_GRQ3_EVIDENCE_MISMATCH")
        for relative, expected in manifest["module_hashes"]:
            path = root / relative
            if not path.is_file() or content_sha256(path.read_bytes()) != expected:
                raise ValueError("MOTH_RUNTIME_MODULE_MISMATCH")
    return manifest


def create_runtime(version: str, workspace: str | Path, **configuration):
    runtime_id = _ALIASES.get(version, version)
    verify_runtime_installation(runtime_id)
    if runtime_id == "moth-runtime/1.0":
        from .v1_0.adapter import create

        return create(workspace, **configuration)
    from .v1_1.runtime import MothRuntimeV11

    return MothRuntimeV11(workspace, **configuration)
