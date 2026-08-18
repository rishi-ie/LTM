"""Crash-safe, content-addressed Moth workspace storage."""

from __future__ import annotations

import fcntl
import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .contracts import CompiledSourceArtifact, MothResult, SessionTurn
from .hashing import canonical_bytes, content_sha256, digest, plain, verify_seal


class WorkspaceStore:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace).resolve()
        self.base = self.workspace / "moth"

    @property
    def initialized(self) -> bool:
        return (self.base / "root.json").is_file() and (self.base / "active.json").is_file()

    @contextmanager
    def lock(self) -> Iterator[None]:
        self.base.mkdir(parents=True, exist_ok=True)
        path = self.base / "field.lock"
        with path.open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _write_bytes(self, path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        with temporary.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def write_json(self, path: Path, payload: Any) -> None:
        self._write_bytes(path, canonical_bytes(payload) + b"\n")

    def read_json(self, path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    def initialize(self, root: dict[str, Any], dimensions: list[dict[str, Any]]) -> None:
        if self.base.exists() and any(self.base.iterdir()):
            raise ValueError("WORKSPACE_EXISTS")
        self.base.mkdir(parents=True, exist_ok=True)
        with self.lock():
            self.write_json(self.base / "root.json", root)
            empty = {
                "parent_sha256": None,
                "root_sha256": root["root_sha256"],
                "active_sources": [],
                "tombstoned_source_ids": [],
            }
            empty["generation_sha256"] = digest(empty, "moth/field-generation/1")
            self.write_json(
                self.base / "generations" / f"{empty['generation_sha256']}.json", empty
            )
            for dimension in dimensions:
                self.write_json(
                    self.base / "dimensions" / f"{dimension['dimension_sha256']}.json", dimension
                )
            active = {
                "generation_sha256": empty["generation_sha256"],
                "dimension_ids": {
                    item["dimension_id"]: item["dimension_sha256"] for item in dimensions
                },
            }
            self.write_json(self.base / "active.json", active)

    def root(self) -> dict[str, Any]:
        if not self.initialized:
            raise ValueError("WORKSPACE_NOT_INITIALIZED")
        root = self.read_json(self.base / "root.json")
        verify_seal(root, "root_sha256", "moth/root/1")
        return root

    def active(self) -> dict[str, Any]:
        return self.read_json(self.base / "active.json")

    def current_generation(self) -> dict[str, Any]:
        active = self.active()
        return self.read_json(
            self.base / "generations" / f"{active['generation_sha256']}.json"
        )

    def publish_source(self, artifact: CompiledSourceArtifact, blob: bytes) -> str:
        source = artifact.source
        with self.lock():
            current = self.current_generation()
            self._store_compiled(artifact, blob)
            artifact_payload = plain(artifact)
            self.write_json(self.base / "sources" / f"{source.source_id}.json", artifact_payload)
            active_sources = dict(current["active_sources"])
            active_sources[source.source_id] = artifact.artifact_sha256
            generation = {
                "parent_sha256": current["generation_sha256"],
                "root_sha256": current["root_sha256"],
                "active_sources": sorted(active_sources.items()),
                "tombstoned_source_ids": [
                    item for item in current["tombstoned_source_ids"] if item != source.source_id
                ],
            }
            generation["generation_sha256"] = digest(generation, "moth/field-generation/1")
            self.write_json(
                self.base / "generations" / f"{generation['generation_sha256']}.json", generation
            )
            active = self.active()
            active["generation_sha256"] = generation["generation_sha256"]
            self.write_json(self.base / "active.json", active)
        return generation["generation_sha256"]

    def _store_compiled(self, artifact: CompiledSourceArtifact, blob: bytes) -> None:
        source = artifact.source
        archive_path = self.base / "archive" / f"{source.source_sha256}.bin"
        if not archive_path.exists():
            self._write_bytes(archive_path, source.text.encode())
        if content_sha256(blob) != artifact.vector_blob_sha256:
            raise ValueError("VECTOR_BLOB_HASH_MISMATCH")
        vector_path = self.base / "vectors" / f"{artifact.vector_blob_sha256}.f32"
        if not vector_path.exists():
            self._write_bytes(vector_path, blob)
        compiled_path = self.base / "compiled" / f"{artifact.artifact_sha256}.json"
        if not compiled_path.exists():
            self.write_json(compiled_path, plain(artifact))

    def store_session_artifact(self, artifact: CompiledSourceArtifact, blob: bytes) -> None:
        with self.lock():
            self._store_compiled(artifact, blob)

    def retract_source(self, source_id: str) -> str:
        with self.lock():
            current = self.current_generation()
            active_sources = dict(current["active_sources"])
            if source_id not in active_sources:
                raise ValueError("SOURCE_NOT_ACTIVE")
            active_sources.pop(source_id)
            generation = {
                "parent_sha256": current["generation_sha256"],
                "root_sha256": current["root_sha256"],
                "active_sources": sorted(active_sources.items()),
                "tombstoned_source_ids": sorted(
                    set(current["tombstoned_source_ids"]) | {source_id}
                ),
            }
            generation["generation_sha256"] = digest(generation, "moth/field-generation/1")
            self.write_json(
                self.base / "generations" / f"{generation['generation_sha256']}.json", generation
            )
            active = self.active()
            active["generation_sha256"] = generation["generation_sha256"]
            self.write_json(self.base / "active.json", active)
            return generation["generation_sha256"]

    def add_turn(self, session_id: str, text: str, artifact_sha256: str | None) -> SessionTurn:
        base = self.base / "sessions" / session_id
        active_path = base / "active.json"
        with self.lock():
            previous = self.read_json(active_path) if active_path.exists() else None
            turn_payload = {
                "session_id": session_id,
                "text": text,
                "artifact_sha256": artifact_sha256,
                "compiled": artifact_sha256 is not None,
                "created_ns": time.time_ns(),
            }
            turn_hash = digest(turn_payload, "moth/session-turn/1")
            turn_payload["turn_sha256"] = turn_hash
            self.write_json(base / "turns" / f"{turn_hash}.json", turn_payload)
            active_turns = list(previous["active_turns"] if previous else []) + [turn_hash]
            overlay = {
                "parent_sha256": previous["overlay_sha256"] if previous else None,
                "session_id": session_id,
                "active_turns": active_turns,
            }
            overlay["overlay_sha256"] = digest(overlay, "moth/session-overlay/1")
            self.write_json(base / "overlays" / f"{overlay['overlay_sha256']}.json", overlay)
            self.write_json(active_path, overlay)
        return SessionTurn(
            turn_hash,
            session_id,
            text,
            artifact_sha256,
            artifact_sha256 is not None,
            turn_payload["created_ns"],
        )

    def forget_turn(self, session_id: str, turn_hash: str) -> str:
        base = self.base / "sessions" / session_id
        with self.lock():
            active = self.read_json(base / "active.json")
            if turn_hash not in active["active_turns"]:
                raise ValueError("TURN_NOT_ACTIVE")
            overlay = {
                "parent_sha256": active["overlay_sha256"],
                "session_id": session_id,
                "active_turns": [item for item in active["active_turns"] if item != turn_hash],
            }
            overlay["overlay_sha256"] = digest(overlay, "moth/session-overlay/1")
            self.write_json(base / "overlays" / f"{overlay['overlay_sha256']}.json", overlay)
            self.write_json(base / "active.json", overlay)
            return overlay["overlay_sha256"]

    def overlay(self, session_id: str) -> dict[str, Any] | None:
        path = self.base / "sessions" / session_id / "active.json"
        return self.read_json(path) if path.exists() else None

    def load_artifact(self, artifact_hash: str) -> dict[str, Any]:
        return self.read_json(self.base / "compiled" / f"{artifact_hash}.json")

    def scoped_artifacts(self, session_id: str, scope_id: str) -> list[dict[str, Any]]:
        artifacts = []
        for _source, artifact_hash in self.current_generation()["active_sources"]:
            artifact = self.load_artifact(artifact_hash)
            if artifact["source"]["scope_id"] in {"global", scope_id}:
                artifacts.append(artifact)
        overlay = self.overlay(session_id)
        if overlay:
            for turn_hash in overlay["active_turns"]:
                turn = self.read_json(
                    self.base / "sessions" / session_id / "turns" / f"{turn_hash}.json"
                )
                if turn["artifact_sha256"]:
                    artifacts.append(self.load_artifact(turn["artifact_sha256"]))
        return artifacts

    def store_named(self, directory: str, identity: str, payload: Any) -> Path:
        path = self.base / directory / f"{identity}.json"
        if not path.exists():
            self.write_json(path, payload)
        return path

    def verify(self) -> tuple[bool, tuple[str, ...]]:
        failures = []
        try:
            from parasite_v1.contracts import digest as parasite_digest

            from .dimensions import validate_dimension

            root = self.root()
            parasite_path = Path(root["parasite_root_path"])
            if (
                not parasite_path.is_file()
                or content_sha256(parasite_path.read_bytes())
                != root["parasite_root_file_sha256"]
            ):
                failures.append("PARASITE_ROOT_HASH_MISMATCH")
            generation = self.current_generation()
            if digest({k: v for k, v in generation.items() if k != "generation_sha256"}, "moth/field-generation/1") != generation["generation_sha256"]:
                failures.append("FIELD_GENERATION_HASH_MISMATCH")
            for path in (self.base / "compiled").glob("*.json"):
                artifact = self.read_json(path)
                artifact_hash = artifact["artifact_sha256"]
                expected_artifact = digest(
                    (
                        artifact["source"],
                        artifact["compiler_root_sha256"],
                        artifact["sentences"],
                        artifact["tokens"],
                        artifact["vector_blob_sha256"],
                        artifact["vector_rows"],
                        artifact["vector_width"],
                    ),
                    "moth/compiled-source/1",
                )
                if expected_artifact != artifact_hash or path.stem != artifact_hash:
                    failures.append("COMPILED_ARTIFACT_HASH_MISMATCH")
                source_bytes = artifact["source"]["text"].encode("utf-8")
                archive = self.base / "archive" / f"{artifact['source']['source_sha256']}.bin"
                if (
                    content_sha256(source_bytes) != artifact["source"]["source_sha256"]
                    or not archive.is_file()
                    or archive.read_bytes() != source_bytes
                ):
                    failures.append("SOURCE_ARCHIVE_HASH_MISMATCH")
                blob_path = self.base / "vectors" / f"{artifact['vector_blob_sha256']}.f32"
                if not blob_path.exists() or content_sha256(blob_path.read_bytes()) != artifact["vector_blob_sha256"]:
                    failures.append("VECTOR_BLOB_HASH_MISMATCH")
                elif len(blob_path.read_bytes()) != artifact["vector_rows"] * artifact["vector_width"] * 4:
                    failures.append("VECTOR_BLOB_SIZE_MISMATCH")
            for path in (self.base / "dimensions").glob("*.json"):
                try:
                    validate_dimension(self.read_json(path))
                except (TypeError, ValueError):
                    failures.append("DIMENSION_HASH_MISMATCH")
            for path in (self.base / "sessions").glob("*/overlays/*.json"):
                overlay = self.read_json(path)
                if digest({k: v for k, v in overlay.items() if k != "overlay_sha256"}, "moth/session-overlay/1") != overlay["overlay_sha256"]:
                    failures.append("SESSION_OVERLAY_HASH_MISMATCH")
            for path in (self.base / "sessions").glob("*/turns/*.json"):
                turn = self.read_json(path)
                if digest({k: v for k, v in turn.items() if k != "turn_sha256"}, "moth/session-turn/1") != turn["turn_sha256"]:
                    failures.append("SESSION_TURN_HASH_MISMATCH")
            for directory, identity, domain in (
                ("bea/fields", "generation_sha256", None),
                ("bea/requests", "request_sha256", None),
                ("bea/certificates", "certificate_sha256", None),
                ("authorizations", "authorization_sha256", "moth/authorization/1"),
                ("renderer-audits", "audit_sha256", "moth/renderer-audit/1"),
            ):
                for path in (self.base / directory).glob("*.json"):
                    value = self.read_json(path)
                    unsigned = dict(value)
                    expected = unsigned.pop(identity)
                    actual = parasite_digest(unsigned) if domain is None else digest(unsigned, domain)
                    if expected != actual or path.stem != expected:
                        failures.append(f"{identity.upper()}_MISMATCH")
            for path in (self.base / "results").glob("*.json"):
                value = self.read_json(path)
                expected = digest(
                    tuple(value[name] for name in MothResult.__slots__ if name != "result_sha256"),
                    "moth/result/1",
                )
                if value["result_sha256"] != expected or path.stem != expected:
                    failures.append("RESULT_SHA256_MISMATCH")
        except Exception as exc:  # noqa: BLE001 - integrity audit reports every corruption mode
            failures.append(str(exc))
        return not failures, tuple(sorted(set(failures)))
