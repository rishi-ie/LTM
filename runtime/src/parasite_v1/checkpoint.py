"""Verified, relocatable workspace checkpoints without provider credentials."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from .contracts import RootProgram, canonical, digest
from .field import FieldStore
from .minimap import MinimapFieldStore
from .observations import events

REVISION = "parasite-checkpoint/1"
RUNTIME_REQUIREMENT = "parasite-vector-native-runtime>=1.0.0a13"
INCLUDED_DIRECTORIES = (
    "roots", "generations", "sources", "mumbranes", "vectors", "minimap-v12",
    "minimap-v13", "results", "responses", "observations", "compiler-cache",
    "decoder-cache",
)
EXCLUDED_COMPONENTS = (
    ".env", "MINIMAX_API_KEY", ".models", "runtime code", "Python dependencies",
    "writer.lock", "catalog.sqlite3-wal", "catalog.sqlite3-shm", "staging", "temporary files",
)


def _sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _fail(code: str) -> None:
    raise ValueError(code)


def _destination(source: Path, output: Path) -> Path:
    destination = output.expanduser().resolve()
    if destination.exists():
        _fail("CHECKPOINT_DESTINATION_EXISTS")
    if destination == source or destination.is_relative_to(source):
        _fail("CHECKPOINT_DESTINATION_INSIDE_WORKSPACE")
    return destination


def _copy_directory(source: Path, destination: Path) -> None:
    """Copy only complete immutable files; temporary artifacts are deliberately skipped."""
    if source.is_symlink():
        _fail("CHECKPOINT_SYMLINK_FORBIDDEN")
    for root, directories, files in os.walk(source):
        current = Path(root)
        relative = current.relative_to(source)
        target = destination / relative
        target.mkdir(parents=True, exist_ok=True)
        directories[:] = sorted(directories)
        for name in directories:
            if (current / name).is_symlink():
                _fail("CHECKPOINT_SYMLINK_FORBIDDEN")
        for name in sorted(files):
            candidate = current / name
            if candidate.is_symlink():
                _fail("CHECKPOINT_SYMLINK_FORBIDDEN")
            if name.startswith(".") or name.endswith(".tmp"):
                continue
            shutil.copy2(candidate, target / name)


def _files(directory: Path) -> tuple[dict[str, Any], ...]:
    values = []
    for path in sorted(item for item in directory.rglob("*") if item.is_file()):
        if path.name in {"checkpoint.json", "writer.lock", "catalog.sqlite3-wal", "catalog.sqlite3-shm"}:
            continue
        if path.name.startswith(".") or path.name.endswith(".tmp"):
            continue
        values.append({
            "path": str(path.relative_to(directory)), "bytes": path.stat().st_size, "sha256": _sha(path),
        })
    return tuple(values)


def _secret_matches(directory: Path) -> int:
    secret = os.environ.get("MINIMAX_API_KEY", "").encode()
    if not secret:
        return 0
    matches = 0
    overlap = len(secret) - 1
    for path in directory.rglob("*"):
        if not path.is_file() or path.name == "checkpoint.json":
            continue
        prior = b""
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                if secret in prior + chunk:
                    matches += 1
                    break
                prior = (prior + chunk)[-overlap:] if overlap else b""
    return matches


def _counts(store: FieldStore) -> dict[str, int]:
    source_rows = store.connection.execute("SELECT manifest_path FROM sources").fetchall()
    mumbranes = sum(
        len(json.loads(store._artifact_path(row["manifest_path"]).read_text(encoding="utf-8")).get("mumbranes", ()))
        for row in source_rows
    )
    observation_events = sum(
        len(events(store.workspace, str(row["turn_id"])))
        for row in store.connection.execute("SELECT turn_id FROM turns")
    )
    return {
        "sources": len(source_rows),
        "generations": int(store.connection.execute("SELECT COUNT(*) FROM generations").fetchone()[0]),
        "mumbranes": mumbranes,
        "results": int(store.connection.execute("SELECT COUNT(*) FROM results").fetchone()[0]),
        "sessions": int(store.connection.execute("SELECT COUNT(*) FROM session_evidence WHERE active=1").fetchone()[0]),
        "observations": observation_events,
    }


def _manifest(store: FieldStore, directory: Path) -> dict[str, Any]:
    root_sha256 = store.root_sha256
    generation = store.active_generation
    if root_sha256 is None or generation is None:
        _fail("CHECKPOINT_SOURCE_INVALID")
    root = RootProgram.load(directory / "roots" / f"{root_sha256}.json")
    compiler_sha256 = str(store.connection.execute(
        "SELECT compiler_sha256 FROM generations WHERE generation_sha256=?", (generation,)
    ).fetchone()[0])
    schema = store.connection.execute(
        "SELECT value FROM metadata WHERE key='schema_revision'"
    ).fetchone()
    base = {
        "revision": REVISION,
        "runtime_requirement": RUNTIME_REQUIREMENT,
        "root_revision": root.revision,
        "root_sha256": root_sha256,
        "compiler_revision": "segment-semantic-v11" if root.revision.endswith("-13") else "historical",
        "compiler_sha256": compiler_sha256,
        "generation_sha256": generation,
        "catalog_schema_revision": None if schema is None else str(schema[0]),
        "counts": _counts(store),
        "included_directories": INCLUDED_DIRECTORIES,
        "excluded_components": EXCLUDED_COMPONENTS,
        "files": _files(directory),
        "api_key_artifact_matches": _secret_matches(directory),
    }
    if base["api_key_artifact_matches"]:
        _fail("CHECKPOINT_SECRET_DETECTED")
    base["total_files"] = len(base["files"])
    base["total_bytes"] = sum(int(item["bytes"]) for item in base["files"])
    return {**base, "checkpoint_sha256": digest(base)}


def _write_manifest(directory: Path, manifest: dict[str, Any]) -> None:
    path = directory / "checkpoint.json"
    path.write_text(canonical(manifest), encoding="utf-8")


def _verify_manifest(directory: Path) -> dict[str, Any]:
    try:
        manifest = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("CHECKPOINT_MANIFEST_CORRUPT") from exc
    checkpoint_sha256 = manifest.pop("checkpoint_sha256", None)
    if checkpoint_sha256 != digest(manifest) or manifest.get("revision") != REVISION:
        _fail("CHECKPOINT_MANIFEST_CORRUPT")
    expected = {item["path"]: item for item in manifest.get("files", ())}
    actual = {item["path"]: item for item in _files(directory)}
    if expected != actual:
        _fail("CHECKPOINT_MANIFEST_CORRUPT")
    return {**manifest, "checkpoint_sha256": checkpoint_sha256}


def _verify_checkpoint(directory: Path) -> dict[str, Any]:
    manifest = _verify_manifest(directory)
    if _secret_matches(directory):
        _fail("CHECKPOINT_SECRET_DETECTED")
    store = FieldStore(directory)
    try:
        verification = store.verify()
        if not verification["verified"]:
            _fail("CHECKPOINT_VERIFICATION_FAILED")
        result_ids = tuple(str(row["result_sha256"]) for row in store.connection.execute(
            "SELECT result_sha256 FROM results ORDER BY result_sha256"
        ))
        for result_sha256 in result_ids:
            if not store.replay(result_sha256)["verified"]:
                _fail("CHECKPOINT_REPLAY_FAILED")
        for row in store.connection.execute("SELECT turn_id FROM turns"):
            events(directory, str(row["turn_id"]))
        root = RootProgram.load(directory / "roots" / f"{store.root_sha256}.json")
        for name in ("minimap-v12", "minimap-v13"):
            minimap = directory / name
            if (minimap / "active.json").is_file():
                MinimapFieldStore(minimap, root).open()
        return {
            "verified": True,
            "replay_agreement": 1.0,
            "result_count": len(result_ids),
            "manifest": manifest,
        }
    finally:
        store.close()


def export_checkpoint(workspace: str | Path, output: str | Path) -> dict[str, Any]:
    """Export a complete field workspace without mutating source state."""
    source = Path(workspace).expanduser().resolve()
    if not source.is_dir() or not (source / "catalog.sqlite3").is_file():
        _fail("CHECKPOINT_SOURCE_INVALID")
    destination = _destination(source, Path(output))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent))
    try:
        store = FieldStore(source)
        try:
            if not store.verify()["verified"]:
                _fail("CHECKPOINT_SOURCE_INVALID")
            # ponytail: catalog backup is the one mutable snapshot; field artifacts are immutable.
            with store._writer():
                target = sqlite3.connect(temporary / "catalog.sqlite3")
                try:
                    store.connection.backup(target)
                finally:
                    target.close()
            for name in INCLUDED_DIRECTORIES:
                path = source / name
                if path.is_dir():
                    _copy_directory(path, temporary / name)
        finally:
            store.close()
        checkpoint_store = FieldStore(temporary)
        try:
            manifest = _manifest(checkpoint_store, temporary)
        finally:
            checkpoint_store.close()
        _write_manifest(temporary, manifest)
        verified = _verify_checkpoint(temporary)
        os.replace(temporary, destination)
        return {
            "disposition": "exported",
            "checkpoint_path": str(destination),
            "checkpoint_sha256": manifest["checkpoint_sha256"],
            "root_sha256": manifest["root_sha256"],
            "generation_sha256": manifest["generation_sha256"],
            "files": manifest["total_files"],
            "bytes": manifest["total_bytes"],
            "verified": verified["verified"],
            "replay_agreement": verified["replay_agreement"],
            "api_key_artifact_matches": 0,
        }
    except (OSError, sqlite3.Error) as exc:
        raise RuntimeError("CHECKPOINT_EXPORT_FAILED") from exc
    finally:
        if temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)
