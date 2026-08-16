"""Immutable source, vector, generation, and session storage."""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import (
    MutationReceipt,
    RootProgram,
    SourceEnvelope,
    SourceSpan,
    canonical,
    digest,
    normalized_anchor_text,
)


def _sha_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, canonical(value).encode())


def _char_to_byte(text: str) -> tuple[int, ...]:
    values = [0]
    total = 0
    for char in text:
        total += len(char.encode("utf-8"))
        values.append(total)
    return tuple(values)


@dataclass(frozen=True, slots=True)
class LoadedMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    tier: str
    session_id: str | None
    segment: SourceSpan
    content: np.ndarray
    inbound: np.ndarray
    outbound: np.ndarray
    context: np.ndarray
    authority: float
    confidence: float
    directional_evidence_eligible: bool
    polarity: str
    modality: str
    scope_id: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    inbound_spans: tuple[SourceSpan, ...] = ()
    outbound_spans: tuple[SourceSpan, ...] = ()
    context_spans: tuple[SourceSpan, ...] = ()
    relation_families: tuple[str, ...] = ()
    quotation: bool = False
    ambiguity: str = "none"
    identity_candidates: tuple[str, ...] = ()
    opaque_spans: tuple[SourceSpan, ...] = ()
    notes: tuple[str, ...] = ()
    inbound_identity_texts: tuple[str, ...] = ()
    outbound_identity_texts: tuple[str, ...] = ()
    inbound_identity_keys: tuple[str, ...] = ()
    outbound_identity_keys: tuple[str, ...] = ()


class FieldStore:
    """Local single-writer store with content-addressed immutable artifacts."""

    def __init__(
        self, workspace: str | Path, *, fault_hook: Callable[[str], None] | None = None
    ):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.database_path = self.workspace / "catalog.sqlite3"
        self.lock_path = self.workspace / "writer.lock"
        self._fault_hook = fault_hook
        self.connection = sqlite3.connect(self.database_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _artifact_path(self, value: str | Path) -> Path:
        """Resolve sealed paths after an atomic workspace-directory publication."""
        path = Path(value)
        if path.exists():
            return path
        if not path.is_absolute():
            return self.workspace / path
        markers = {"sources", "mumbranes", "vectors", "generations", "results", "responses"}
        for index in range(len(path.parts) - 1, -1, -1):
            if path.parts[index] in markers:
                relocated = self.workspace.joinpath(*path.parts[index:]).resolve()
                if relocated.is_relative_to(self.workspace) and relocated.exists():
                    return relocated
        return path

    def _fault(self, point: str) -> None:
        if self._fault_hook is not None:
            self._fault_hook(point)

    def _schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS generations (
                generation_sha256 TEXT PRIMARY KEY,
                parent_sha256 TEXT,
                root_sha256 TEXT NOT NULL,
                compiler_sha256 TEXT NOT NULL,
                manifest_path TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS sources (
                source_id TEXT PRIMARY KEY,
                source_sha256 TEXT NOT NULL,
                tier TEXT NOT NULL,
                session_id TEXT,
                authority REAL NOT NULL,
                scope_id TEXT NOT NULL,
                active INTEGER NOT NULL,
                source_path TEXT NOT NULL,
                manifest_path TEXT NOT NULL,
                sidecar_path TEXT NOT NULL,
                sidecar_sha256 TEXT NOT NULL,
                compiler_sha256 TEXT NOT NULL,
                created_generation TEXT NOT NULL,
                valid_from INTEGER,
                valid_to INTEGER,
                source_kind TEXT NOT NULL DEFAULT 'factual'
            );
            CREATE TABLE IF NOT EXISTS generation_sources (
                generation_sha256 TEXT NOT NULL REFERENCES generations(generation_sha256),
                source_id TEXT NOT NULL REFERENCES sources(source_id),
                PRIMARY KEY (generation_sha256, source_id)
            );
            CREATE TABLE IF NOT EXISTS transactions (
                idempotency_key TEXT PRIMARY KEY,
                request_sha256 TEXT NOT NULL,
                receipt_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS turns (
                turn_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                reality_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                prompt_sha256 TEXT NOT NULL,
                prompt_text TEXT NOT NULL,
                status TEXT NOT NULL,
                result_sha256 TEXT,
                response_json TEXT
            );
            CREATE TABLE IF NOT EXISTS session_evidence (
                source_id TEXT PRIMARY KEY REFERENCES sources(source_id),
                session_id TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                active INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_evidence_kinds (
                source_id TEXT PRIMARY KEY REFERENCES session_evidence(source_id),
                evidence_kind TEXT NOT NULL CHECK(evidence_kind IN ('assertion','preference'))
            );
            CREATE TABLE IF NOT EXISTS results (
                result_sha256 TEXT PRIMARY KEY,
                request_id TEXT NOT NULL,
                generation_sha256 TEXT NOT NULL,
                result_path TEXT NOT NULL,
                response_path TEXT
            );
            CREATE TABLE IF NOT EXISTS assistant_transcripts (
                turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id),
                authority REAL NOT NULL,
                response_sha256 TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS turn_frontier_checkpoints (
                turn_id TEXT NOT NULL REFERENCES turns(turn_id),
                iteration INTEGER NOT NULL,
                checkpoint_json TEXT NOT NULL,
                checkpoint_sha256 TEXT NOT NULL,
                PRIMARY KEY (turn_id, iteration)
            );
            """
        )
        self.connection.commit()
        schema = self.connection.execute(
            "SELECT value FROM metadata WHERE key='schema_revision'"
        ).fetchone()
        if schema is not None and schema["value"] != "parasite-catalog/1":
            raise ValueError("CATALOG_SCHEMA_MISMATCH")
        if schema is None:
            with self.connection:
                self.connection.execute(
                    "INSERT INTO metadata(key,value) VALUES ('schema_revision','parasite-catalog/1')"
                )
        columns = {
            str(row["name"]) for row in self.connection.execute("PRAGMA table_info(sources)")
        }
        with self.connection:
            if "valid_from" not in columns:
                self.connection.execute("ALTER TABLE sources ADD COLUMN valid_from INTEGER")
            if "valid_to" not in columns:
                self.connection.execute("ALTER TABLE sources ADD COLUMN valid_to INTEGER")
            if "source_kind" not in columns:
                self.connection.execute("ALTER TABLE sources ADD COLUMN source_kind TEXT NOT NULL DEFAULT 'factual'")

    @contextlib.contextmanager
    def _writer(self) -> Iterator[None]:
        self.lock_path.touch(exist_ok=True)
        with self.lock_path.open("r+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def close(self) -> None:
        self.connection.close()

    def _metadata(self, key: str) -> str | None:
        row = self.connection.execute("SELECT value FROM metadata WHERE key=?", (key,)).fetchone()
        return None if row is None else str(row["value"])

    @property
    def active_generation(self) -> str | None:
        return self._metadata("active_generation")

    @property
    def root_sha256(self) -> str | None:
        return self._metadata("root_sha256")

    def init(self, root: RootProgram) -> MutationReceipt:
        request_sha256 = digest(("init", root.sha256))
        previous = self.transaction("init", request_sha256)
        if previous is not None:
            return previous
        with self._writer():
            if self.root_sha256 is not None:
                raise ValueError("ALREADY_INITIALIZED")
            root_path = self.workspace / "roots" / f"{root.sha256}.json"
            _atomic_json(root_path, root.as_config())
            empty_compiler = digest(("compiler-unset", root.sha256))
            manifest = {
                "revision": "field-generation/1",
                "parent_sha256": None,
                "root_sha256": root.sha256,
                "compiler_sha256": empty_compiler,
                "sources": [],
                "tombstones": [],
            }
            generation = digest(manifest)
            generation_path = self.workspace / "generations" / generation / "manifest.json"
            _atomic_json(generation_path, {**manifest, "generation_sha256": generation})
            receipt = MutationReceipt("initialized", "init", None, generation, (root.sha256,))
            with self.connection:
                self.connection.execute(
                    "INSERT INTO generations VALUES (?,NULL,?,?,?,CURRENT_TIMESTAMP)",
                    (generation, root.sha256, empty_compiler, str(generation_path)),
                )
                self.connection.executemany(
                    "INSERT INTO metadata(key,value) VALUES (?,?)",
                    (("root_sha256", root.sha256), ("active_generation", generation)),
                )
                self.connection.execute(
                    "INSERT INTO transactions VALUES (?,?,?)",
                    ("init", request_sha256, canonical(receipt)),
                )
            return receipt

    def transaction(self, key: str, request_sha256: str) -> MutationReceipt | None:
        row = self.connection.execute(
            "SELECT request_sha256,receipt_json FROM transactions WHERE idempotency_key=?", (key,)
        ).fetchone()
        if row is None:
            return None
        if row["request_sha256"] != request_sha256:
            raise ValueError("IDEMPOTENCY_CONFLICT")
        value = json.loads(row["receipt_json"])
        return MutationReceipt(
            value["disposition"], value["transaction_id"],
            value["parent_generation_sha256"], value["generation_sha256"],
            tuple(value["artifact_sha256s"]), tuple(value["failure_codes"]),
        )

    def _record_transaction(
        self, key: str, request_sha256: str, receipt: MutationReceipt
    ) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO transactions VALUES (?,?,?)",
                (key, request_sha256, canonical(receipt)),
            )

    def archive(self, source: SourceEnvelope) -> tuple[Path, Path]:
        root = self.workspace / "sources" / source.source_sha256
        source_path = root / "source.bin"
        offsets_path = root / "offsets.json"
        if source_path.exists() and _sha_file(source_path) != source.source_sha256:
            raise ValueError("SOURCE_ARCHIVE_CORRUPT")
        if not source_path.exists():
            _atomic_bytes(source_path, source.source_bytes)
            _atomic_json(offsets_path, {"revision": "offset-map/1", "offsets": _char_to_byte(source.text)})
        return source_path, offsets_path

    def publish(
        self,
        source: SourceEnvelope,
        compilation: Any,
        *,
        idempotency_key: str,
        expected_parent: str | None = None,
        evidence_kind: str | None = None,
    ) -> MutationReceipt:
        if evidence_kind not in {None, "assertion", "preference"}:
            raise ValueError("SESSION_EVIDENCE_KIND_INVALID")
        if source.tier == "secondary" and evidence_kind is None:
            evidence_kind = "assertion"
        if source.tier != "secondary" and evidence_kind is not None:
            raise ValueError("SESSION_EVIDENCE_KIND_REQUIRED")
        request_sha256 = digest((source.source_sha256, source.tier, source.session_id, evidence_kind, source.kind, source.document_anchor_text))
        previous = self.transaction(idempotency_key, request_sha256)
        if previous is not None:
            return previous
        if (source.tenant_id, source.reality_id) != (
            self._root_identity("tenant_id"),
            self._root_identity("reality_id"),
        ):
            raise ValueError("REALITY_ISOLATION_FAILURE")
        with self._writer():
            parent = self.active_generation
            if parent is None or self.root_sha256 is None:
                raise ValueError("ROOT_NOT_INITIALIZED")
            if expected_parent is not None and expected_parent != parent:
                raise ValueError("PARENT_STALE")
            generation_row = self.connection.execute(
                "SELECT compiler_sha256 FROM generations WHERE generation_sha256=?", (parent,)
            ).fetchone()
            source_count = int(self.connection.execute(
                "SELECT COUNT(*) AS count FROM sources WHERE active=1 AND source_kind='factual'"
            ).fetchone()["count"])
            if (
                source.kind == "factual"
                and
                source_count
                and generation_row is not None
                and generation_row["compiler_sha256"] != compilation.compiler_sha256
            ):
                raise ValueError("COMPILER_FINGERPRINT_MISMATCH")
            existing = self.connection.execute(
                "SELECT source_sha256,active FROM sources WHERE source_id=?", (source.source_id,)
            ).fetchone()
            if existing is not None:
                if existing["source_sha256"] == source.source_sha256 and existing["active"]:
                    receipt = MutationReceipt(
                        "committed", idempotency_key, parent, parent, (),
                    )
                    self._record_transaction(idempotency_key, request_sha256, receipt)
                    return receipt
                raise ValueError("SOURCE_IDENTITY_CONFLICT")
            source_path, _ = self.archive(source)
            staging = self.workspace / "staging" / uuid.uuid4().hex
            staging.mkdir(parents=True)
            try:
                arrays = compilation.arrays
                sidecar_candidate = staging / "vectors.npz"
                with sidecar_candidate.open("wb") as handle:
                    np.savez(handle, **arrays)
                    handle.flush()
                    os.fsync(handle.fileno())
                sidecar_sha256 = _sha_file(sidecar_candidate)
                sidecar_path = self.workspace / "vectors" / f"{sidecar_sha256}.npz"
                sidecar_path.parent.mkdir(parents=True, exist_ok=True)
                if sidecar_path.exists():
                    if _sha_file(sidecar_path) != sidecar_sha256:
                        raise ValueError("VECTOR_HASH_MISMATCH")
                else:
                    os.replace(sidecar_candidate, sidecar_path)
                mumbranes = []
                for index, segment in enumerate(compilation.segments):
                    base = {
                        "revision": "vector-mumbrane/1",
                        "source_id": source.source_id,
                        "source_sha256": source.source_sha256,
                        "root_sha256": self.root_sha256,
                        "compiler_sha256": compilation.compiler_sha256,
                        "tier": source.tier,
                        "source_kind": source.kind,
                        "document_anchor_text": source.document_anchor_text,
                        "session_id": source.session_id,
                        "segment": segment.segment,
                        "row": index,
                        "authority": source.authority,
                        "confidence": segment.confidence,
                        "directional_evidence_eligible": segment.directional_evidence_eligible,
                        "polarity": getattr(segment, "polarity", "positive"),
                        "modality": getattr(segment, "modality", "asserted"),
                        "inbound_count": len(segment.inbound),
                        "outbound_count": len(segment.outbound),
                        "context_count": len(segment.context),
                        "inbound_spans": segment.inbound,
                        "outbound_spans": segment.outbound,
                        "context_spans": segment.context,
                        "relation_families": getattr(segment, "relation_families", ()),
                        "quotation": getattr(segment, "quotation", False),
                        "ambiguity": getattr(segment, "ambiguity", "none"),
                        "identity_candidates": getattr(segment, "identity_candidates", ()),
                        "inbound_identity_texts": getattr(segment, "inbound_identity_texts", ()),
                        "outbound_identity_texts": getattr(segment, "outbound_identity_texts", ()),
                        "inbound_identity_keys": getattr(segment, "inbound_identity_keys", ()),
                        "outbound_identity_keys": getattr(segment, "outbound_identity_keys", ()),
                        "opaque_spans": getattr(segment, "opaque_spans", ()),
                        "notes": getattr(segment, "notes", ()),
                        "sidecar_sha256": sidecar_sha256,
                        "compiler_evidence_sha256": compilation.evidence_sha256,
                    }
                    mumbrane_id = digest(("mumbrane-id/1", base))
                    mumbranes.append({**base, "mumbrane_id": mumbrane_id,
                                      "mumbrane_sha256": digest((mumbrane_id, base))})
                source_manifest = {
                    "revision": "compiled-source/1",
                    "source_id": source.source_id,
                    "source_sha256": source.source_sha256,
                    "compiler_sha256": compilation.compiler_sha256,
                    "evidence_sha256": compilation.evidence_sha256,
                    "sidecar_sha256": sidecar_sha256,
                    "sidecar_path": str(sidecar_path),
                    "disposition": compilation.disposition,
                    "document_anchor_text": source.document_anchor_text,
                    "mumbranes": mumbranes,
                    "alias_links": getattr(compilation, "alias_links", ()),
                    "policies": getattr(compilation, "policies", ()),
                    "reasoning_policies": getattr(compilation, "reasoning_policies", ()),
                }
                source_manifest_sha256 = digest(source_manifest)
                manifest_path = self.workspace / "mumbranes" / f"{source_manifest_sha256}.json"
                _atomic_json(manifest_path, source_manifest)
                self._verify_source_artifacts(source_manifest, manifest_path)
                self._fault("after_artifact_stage")
                with self.connection:
                    self.connection.execute(
                        """INSERT INTO sources (
                               source_id,source_sha256,tier,session_id,authority,scope_id,active,
                               source_path,manifest_path,sidecar_path,sidecar_sha256,
                               compiler_sha256,created_generation,valid_from,valid_to,source_kind
                           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            source.source_id, source.source_sha256, source.tier,
                            source.session_id, source.authority, source.scope_id, 1,
                            str(source_path), str(manifest_path), str(sidecar_path),
                            sidecar_sha256, compilation.compiler_sha256, parent,
                            source.valid_from, source.valid_to, source.kind,
                        ),
                    )
                    if source.tier == "secondary":
                        self.connection.execute(
                            "INSERT INTO session_evidence VALUES (?,?,?,1)",
                            (source.source_id, source.session_id, source.source_sha256),
                        )
                        self.connection.execute(
                            "INSERT INTO session_evidence_kinds VALUES (?,?)",
                            (source.source_id, evidence_kind),
                        )
                    self._fault("after_source_row")
                    generation_compiler = (
                        compilation.compiler_sha256 if source.kind == "factual"
                        else str(generation_row["compiler_sha256"])
                    )
                    generation = self._publish_generation(parent, generation_compiler)
                    self._fault("after_pointer_swap")
                    receipt = MutationReceipt(
                        "committed", idempotency_key, parent, generation,
                        (source.source_sha256, source_manifest_sha256, sidecar_sha256),
                    )
                    self.connection.execute(
                        "INSERT INTO transactions VALUES (?,?,?)",
                        (idempotency_key, request_sha256, canonical(receipt)),
                    )
                return receipt
            finally:
                shutil.rmtree(staging, ignore_errors=True)

    def _publish_generation(self, parent: str, compiler_sha256: str) -> str:
        rows = self.connection.execute(
            "SELECT source_id FROM sources WHERE active=1 ORDER BY source_id"
        ).fetchall()
        active = [str(row["source_id"]) for row in rows]
        tombstones = [
            str(row["source_id"])
            for row in self.connection.execute(
                "SELECT source_id FROM sources WHERE active=0 ORDER BY source_id"
            )
        ]
        alias_sha256 = None
        alias_path = None
        if self._root_revision() == "parasite-root/vector-native-15":
            alias = self._alias_artifact(active)
            alias_sha256 = digest(alias)
            alias_path = self.workspace / "aliases" / f"{alias_sha256}.json"
            if not alias_path.exists():
                _atomic_json(alias_path, alias)
        manifest = {
            "revision": "field-generation/1",
            "parent_sha256": parent,
            "root_sha256": self.root_sha256,
            "compiler_sha256": compiler_sha256,
            "sources": active,
            "tombstones": tombstones,
            "alias_sha256": alias_sha256,
            "alias_path": str(alias_path) if alias_path else None,
        }
        generation = digest(manifest)
        path = self.workspace / "generations" / generation / "manifest.json"
        _atomic_json(path, {**manifest, "generation_sha256": generation})
        self.connection.execute(
            "INSERT INTO generations VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
            (generation, parent, self.root_sha256, compiler_sha256, str(path)),
        )
        self.connection.executemany(
            "INSERT INTO generation_sources VALUES (?,?)",
            ((generation, source_id) for source_id in active),
        )
        self.connection.execute(
            "INSERT OR REPLACE INTO metadata(key,value) VALUES ('active_generation',?)",
            (generation,),
        )
        return generation

    def _alias_artifact(self, active: list[str]) -> dict[str, Any]:
        """Build a sealed, provenance-preserving alias map from active evidence."""
        rows = self.connection.execute(
            "SELECT source_id,manifest_path FROM sources WHERE active=1 ORDER BY source_id"
        ).fetchall()
        names: dict[str, set[str]] = {}
        declared_links: list[dict[str, str]] = []
        provenance: dict[str, list[dict[str, str]]] = {}
        for row in rows:
            record = json.loads(self._artifact_path(row["manifest_path"]).read_text(encoding="utf-8"))
            declared_links.extend(record.get("alias_links", ()))
            for item in record.get("mumbranes", ()):
                for direction in ("inbound", "outbound"):
                    for text, key in zip(item.get(f"{direction}_identity_texts", ()), item.get(f"{direction}_identity_keys", ()), strict=True):
                        names.setdefault(key, set()).add(normalized_anchor_text(text))
                        provenance.setdefault(key, []).append({"source_id": str(row["source_id"]), "text": text})
        parent = {key: key for key in names}
        def find(key: str) -> str:
            while parent[key] != key:
                parent[key] = parent[parent[key]]; key = parent[key]
            return key
        links = []
        for row in declared_links:
            left, right = str(row.get("left_key", "")), str(row.get("right_key", ""))
            if left not in parent or right not in parent or left == right:
                continue
            root_left, root_right = find(left), find(right)
            if root_left != root_right:
                parent[max(root_left, root_right)] = min(root_left, root_right)
            links.append({"left_key": left, "right_key": right, "rule": str(row.get("rule", "candidate_only"))})
        groups: dict[str, list[str]] = {}
        for key in names:
            groups.setdefault(find(key), []).append(key)
        mapping = {key: digest(("alias-cluster-v1", tuple(sorted(group))))
                   for group in groups.values() for key in group}
        return {"revision": "grounded-alias-clusters-v2", "active_sources": active,
                "links": links, "provenance": provenance, "mapping": mapping}

    def alias_mapping(self, generation: str) -> dict[str, str]:
        path = self.workspace / "generations" / generation / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not manifest.get("alias_path"):
            return {}
        alias_path = self._artifact_path(manifest["alias_path"])
        payload = json.loads(alias_path.read_text(encoding="utf-8"))
        if digest(payload) != manifest.get("alias_sha256"):
            raise ValueError("ALIAS_ARTIFACT_CORRUPT")
        return {str(key): str(value) for key, value in payload.get("mapping", {}).items()}

    def _verify_source_artifacts(self, record: dict[str, Any], manifest_path: Path) -> None:
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if canonical(loaded) != canonical(record):
            raise ValueError("SOURCE_MANIFEST_MISMATCH")
        sidecar = self._artifact_path(record["sidecar_path"])
        if _sha_file(sidecar) != record["sidecar_sha256"]:
            raise ValueError("VECTOR_HASH_MISMATCH")
        with np.load(sidecar, allow_pickle=False) as arrays:
            required = {"content", "inbound", "outbound", "context", "inbound_mask",
                        "outbound_mask", "context_mask"}
            if set(arrays.files) != required:
                raise ValueError("VECTOR_SCHEMA_INVALID")
            content = arrays["content"]
            count = len(record["mumbranes"])
            if content.shape != (count, 384) or not np.isfinite(content).all():
                raise ValueError("VECTOR_DIMENSION_INVALID")
            for name in ("inbound", "outbound", "context"):
                if arrays[name].shape != (count, self._root_slot_limit(), 384) or not np.isfinite(arrays[name]).all():
                    raise ValueError("VECTOR_DIMENSION_INVALID")
            for name in ("inbound_mask", "outbound_mask", "context_mask"):
                if arrays[name].shape != (count, self._root_slot_limit()) or not np.isin(arrays[name], (0, 1)).all():
                    raise ValueError("VECTOR_SCHEMA_INVALID")
            norms = np.linalg.norm(content, axis=1)
            if count and not np.allclose(norms, 1.0, atol=1e-5):
                raise ValueError("VECTOR_NORM_INVALID")
            for band, mask_name in (("inbound", "inbound_mask"), ("outbound", "outbound_mask"), ("context", "context_mask")):
                values, mask = arrays[band], arrays[mask_name].astype(bool)
                if mask.any() and not np.allclose(np.linalg.norm(values[mask], axis=1), 1.0, atol=1e-5):
                    raise ValueError("VECTOR_NORM_INVALID")
                if np.any(values[~mask]):
                    raise ValueError("VECTOR_UNUSED_ROW_INVALID")
            if self._root_revision() in {"parasite-root/vector-native-3", "parasite-root/vector-native-5", "parasite-root/vector-native-7", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17", "parasite-root/vector-native-18"}:
                for item in record["mumbranes"]:
                    for direction in ("inbound", "outbound"):
                        count = int(item[f"{direction}_count"])
                        texts = item.get(f"{direction}_identity_texts", ())
                        keys = item.get(f"{direction}_identity_keys", ())
                        if bool(item["directional_evidence_eligible"]) and (
                            len(texts) != count or len(keys) != count
                            or any(not isinstance(text, str) or not text for text in texts)
                            or any(not isinstance(key, str) or len(key) != 64 for key in keys)
                        ):
                            raise ValueError("ENDPOINT_IDENTITY_METADATA_INVALID")
                        identity_value = (lambda text: normalized_anchor_text(text)
                                          if self._root_revision() in {"parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17", "parasite-root/vector-native-18"}
                                          else text)
                        expected = tuple(digest((
                            "endpoint-identity/1", self.root_sha256,
                            "directional-projection-v3", identity_value(text).encode("utf-8"),
                        )) for text in texts)
                        if tuple(keys) != expected:
                            raise ValueError("ENDPOINT_IDENTITY_HASH_MISMATCH")

    def retract(self, source_id: str, *, idempotency_key: str) -> MutationReceipt:
        request_sha256 = digest(("retract", source_id))
        previous = self.transaction(idempotency_key, request_sha256)
        if previous is not None:
            return previous
        with self._writer():
            row = self.connection.execute(
                "SELECT active,compiler_sha256 FROM sources WHERE source_id=?", (source_id,)
            ).fetchone()
            if row is None or not row["active"]:
                raise ValueError("SOURCE_NOT_ACTIVE")
            parent = self.active_generation
            generation_row = self.connection.execute(
                "SELECT compiler_sha256 FROM generations WHERE generation_sha256=?", (parent,)
            ).fetchone()
            if generation_row is None:
                raise ValueError("GENERATION_NOT_FOUND")
            with self.connection:
                self.connection.execute("UPDATE sources SET active=0 WHERE source_id=?", (source_id,))
                self.connection.execute(
                    "UPDATE session_evidence SET active=0 WHERE source_id=?", (source_id,)
                )
                generation = self._publish_generation(
                    str(parent), str(generation_row["compiler_sha256"]),
                )
                receipt = MutationReceipt("retracted", idempotency_key, parent, generation, ())
                self.connection.execute(
                    "INSERT INTO transactions VALUES (?,?,?)",
                    (idempotency_key, request_sha256, canonical(receipt)),
                )
            return receipt

    def clear_session(self, session_id: str, *, idempotency_key: str) -> MutationReceipt:
        request_sha256 = digest(("clear-session", session_id))
        previous = self.transaction(idempotency_key, request_sha256)
        if previous is not None:
            return previous
        with self._writer():
            parent = self.active_generation
            with self.connection:
                self.connection.execute(
                    "UPDATE sources SET active=0 WHERE session_id=?", (session_id,)
                )
                self.connection.execute(
                    "UPDATE session_evidence SET active=0 WHERE session_id=?", (session_id,)
                )
                generation_row = self.connection.execute(
                    "SELECT compiler_sha256 FROM generations WHERE generation_sha256=?",
                    (parent,),
                ).fetchone()
                compiler = str(generation_row["compiler_sha256"])
                generation = self._publish_generation(str(parent), compiler)
                receipt = MutationReceipt("cleared", idempotency_key, parent, generation, ())
                self.connection.execute(
                    "INSERT INTO transactions VALUES (?,?,?)",
                    (idempotency_key, request_sha256, canonical(receipt)),
                )
            return receipt

    def pin(
        self, session_id: str | None, generation_sha256: str | None = None,
    ) -> tuple[str, tuple[LoadedMumbrane, ...]]:
        generation = generation_sha256 or self.active_generation
        if generation is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        if generation_sha256 is None:
            rows = self.connection.execute(
                """SELECT * FROM sources WHERE active=1 AND source_kind='factual'
                   AND (tier IN ('primary','weight') OR session_id=?) ORDER BY source_id""",
                (session_id,),
            ).fetchall()
        else:
            exists = self.connection.execute(
                "SELECT 1 FROM generations WHERE generation_sha256=?", (generation,),
            ).fetchone()
            if exists is None:
                raise ValueError("GENERATION_NOT_FOUND")
            rows = self.connection.execute(
                """SELECT s.* FROM sources s
                   JOIN generation_sources g ON g.source_id=s.source_id
                   WHERE g.generation_sha256=?
                   AND s.source_kind='factual'
                   AND (s.tier IN ('primary','weight') OR s.session_id=?)
                   ORDER BY s.source_id""",
                (generation, session_id),
            ).fetchall()
        output = []
        for row in rows:
            output.extend(self._load_source(row))
        if len(output) > int(self._root_identity("field_limit")):
            raise ValueError("FIELD_LIMIT_EXCEEDED")
        return generation, tuple(output)

    def store_frontier_checkpoint(
        self, turn_id: str, iteration: int, state: Any, window: Any,
    ) -> None:
        payload = {"state": state, "window": window}
        value = canonical(payload)
        checksum = digest(payload)
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO turn_frontier_checkpoints VALUES (?,?,?,?)",
                (turn_id, iteration, value, checksum),
            )

    def frontier_checkpoints(self, turn_id: str) -> tuple[dict[str, Any], ...]:
        rows = self.connection.execute(
            "SELECT * FROM turn_frontier_checkpoints WHERE turn_id=? ORDER BY iteration",
            (turn_id,),
        ).fetchall()
        output = []
        for row in rows:
            value = json.loads(row["checkpoint_json"])
            if digest(value) != row["checkpoint_sha256"]:
                raise ValueError("FRONTIER_CHECKPOINT_CORRUPT")
            output.append(value)
        return tuple(output)

    def turn(self, turn_id: str) -> dict[str, Any] | None:
        row = self.connection.execute("SELECT * FROM turns WHERE turn_id=?", (turn_id,)).fetchone()
        return None if row is None else dict(row)

    def store_assistant_transcript(self, turn_id: str, response_text: str) -> None:
        """Store an authority-zero occurrence, never a source or generation member."""
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO assistant_transcripts VALUES (?,?,?)",
                (turn_id, 0.0, digest(response_text.encode())),
            )

    def _load_source(self, row: sqlite3.Row) -> tuple[LoadedMumbrane, ...]:
        manifest_path = self._artifact_path(row["manifest_path"])
        record = json.loads(manifest_path.read_text(encoding="utf-8"))
        self._verify_source_artifacts(record, manifest_path)
        source = SourceEnvelope(
            tenant_id=self._root_identity("tenant_id"),
            reality_id=self._root_identity("reality_id"),
            source_id=row["source_id"], tier=row["tier"],
            source_bytes=self._artifact_path(row["source_path"]).read_bytes(), source_sha256=row["source_sha256"],
            authority=float(row["authority"]), scope_id=row["scope_id"],
            session_id=row["session_id"],
            kind=str(row["source_kind"]),
        )
        with np.load(self._artifact_path(row["sidecar_path"]), allow_pickle=False) as payload:
            arrays = {name: payload[name] for name in payload.files}
        values = []
        for item in record["mumbranes"]:
            index = int(item["row"])
            span = SourceSpan(**item["segment"])
            span.validate(source)
            inbound_spans = tuple(SourceSpan(**value) for value in item.get("inbound_spans", ()))
            outbound_spans = tuple(SourceSpan(**value) for value in item.get("outbound_spans", ()))
            context_spans = tuple(SourceSpan(**value) for value in item.get("context_spans", ()))
            opaque_spans = tuple(SourceSpan(**value) for value in item.get("opaque_spans", ()))
            for grounding in (*inbound_spans, *outbound_spans, *context_spans, *opaque_spans):
                grounding.validate(source)
            values.append(LoadedMumbrane(
                item["mumbrane_id"], row["source_id"], row["source_sha256"], row["tier"],
                row["session_id"], span, arrays["content"][index],
                arrays["inbound"][index][arrays["inbound_mask"][index].astype(bool)],
                arrays["outbound"][index][arrays["outbound_mask"][index].astype(bool)],
                arrays["context"][index][arrays["context_mask"][index].astype(bool)],
                float(row["authority"]), float(item["confidence"]),
                bool(item["directional_evidence_eligible"]),
                str(item.get("polarity", "positive")), str(item.get("modality", "asserted")),
                str(row["scope_id"]), row["valid_from"], row["valid_to"],
                inbound_spans, outbound_spans, context_spans,
                tuple(item.get("relation_families", ())), bool(item.get("quotation", False)),
                str(item.get("ambiguity", "none")), tuple(item.get("identity_candidates", ())),
                opaque_spans, tuple(item.get("notes", ())),
                tuple(item.get("inbound_identity_texts", ())),
                tuple(item.get("outbound_identity_texts", ())),
                tuple(item.get("inbound_identity_keys", ())),
                tuple(item.get("outbound_identity_keys", ())),
            ))
        return tuple(values)

    def _root_identity(self, name: str) -> str:
        root_path = next((self.workspace / "roots").glob("*.json"))
        return str(json.loads(root_path.read_text(encoding="utf-8"))[name])

    def _root_revision(self) -> str:
        return self._root_identity("revision")

    def _root_slot_limit(self) -> int:
        root_path = next((self.workspace / "roots").glob("*.json"))
        return int(json.loads(root_path.read_text(encoding="utf-8"))["slot_limit"])

    def reserve_turn(
        self, *, turn_id: str, tenant_id: str, reality_id: str, session_id: str, prompt: str
    ) -> dict[str, Any] | None:
        prompt_sha256 = digest(prompt.encode())
        # INSERT OR IGNORE makes reservation safe if a process is interrupted
        # or two resumptions race for the same request ID.
        with self.connection:
            cursor = self.connection.execute(
                "INSERT OR IGNORE INTO turns VALUES (?,?,?,?,?,?,'reserved',NULL,NULL)",
                (turn_id, tenant_id, reality_id, session_id, prompt_sha256, prompt),
            )
        if cursor.rowcount == 1:
            return None
        row = self.connection.execute("SELECT * FROM turns WHERE turn_id=?", (turn_id,)).fetchone()
        if row is None:  # pragma: no cover - defensive SQLite integrity guard
            raise RuntimeError("TURN_RESERVATION_MISSING")
        if any((
            row["prompt_sha256"] != prompt_sha256,
            row["session_id"] != session_id,
            row["tenant_id"] != tenant_id,
            row["reality_id"] != reality_id,
        )):
            raise ValueError("IDEMPOTENCY_CONFLICT")
        return dict(row)

    def update_turn(self, turn_id: str, status: str, **values: Any) -> None:
        allowed = {"result_sha256", "response_json"}
        if set(values) - allowed:
            raise ValueError("TURN_UPDATE_INVALID")
        assignments = ["status=?", *(f"{key}=?" for key in values)]
        with self.connection:
            self.connection.execute(
                f"UPDATE turns SET {','.join(assignments)} WHERE turn_id=?",
                (status, *values.values(), turn_id),
            )

    def store_result(self, request_id: str, result: Any, response: Any) -> tuple[Path, Path]:
        result_path = self.workspace / "results" / f"{result.result_sha256}.json"
        response_sha256 = digest(response)
        response_path = self.workspace / "responses" / f"{response_sha256}.json"
        _atomic_json(result_path, result)
        _atomic_json(response_path, response)
        with self.connection:
            self.connection.execute(
                "INSERT OR REPLACE INTO results VALUES (?,?,?,?,?)",
                (result.result_sha256, request_id, result.generation_sha256,
                 str(result_path), str(response_path)),
            )
        return result_path, response_path

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        query = "SELECT COUNT(*) AS count FROM sources WHERE active=1"
        active = int(self.connection.execute(query).fetchone()["count"])
        secondary = int(self.connection.execute(
            "SELECT COUNT(*) AS count FROM sources WHERE active=1 AND session_id IS ?",
            (session_id,),
        ).fetchone()["count"]) if session_id else 0
        return {
            "revision": "parasite-field/1",
            "root_sha256": self.root_sha256,
            "active_generation": self.active_generation,
            "active_sources": active,
            "session_sources": secondary,
            "active_policy_mumbranes": len(self.policy_mumbranes()),
            "active_reasoning_policy_mumbranes": len(self.reasoning_policy_mumbranes()),
            "verified": self.verify()["verified"],
        }

    def source(self, source_id: str) -> dict[str, Any]:
        row = self.connection.execute(
            """SELECT source_id,source_sha256,tier,source_kind,session_id,authority,scope_id,active,
                      compiler_sha256,created_generation
               FROM sources WHERE source_id=?""",
            (source_id,),
        ).fetchone()
        if row is None:
            raise ValueError("SOURCE_NOT_FOUND")
        return dict(row)

    def policy_mumbranes(self, generation_sha256: str | None = None) -> tuple[Any, ...]:
        """Reload policy records from immutable manifests; no policy index is persisted."""
        from .contracts import PolicyMumbrane

        generation = generation_sha256 or self.active_generation
        if generation is None:
            return ()
        rows = self.connection.execute(
            """SELECT s.* FROM sources s JOIN generation_sources g ON g.source_id=s.source_id
               WHERE g.generation_sha256=? AND s.active=1 AND s.source_kind='behavioral_policy'
               ORDER BY s.source_id""", (generation,),
        ).fetchall()
        values = []
        for row in rows:
            manifest_path = self._artifact_path(row["manifest_path"])
            record = json.loads(manifest_path.read_text(encoding="utf-8"))
            self._verify_source_artifacts(record, manifest_path)
            for item in record.get("policies", ()):
                span = SourceSpan(**item["span"])
                source = SourceEnvelope(
                    self._root_identity("tenant_id"), self._root_identity("reality_id"),
                    row["source_id"], row["tier"], self._artifact_path(row["source_path"]).read_bytes(),
                    row["source_sha256"], authority=float(row["authority"]),
                    scope_id=row["scope_id"], kind="behavioral_policy",
                )
                span.validate(source)
                base = {key: item[key] for key in (
                    "intent", "phase", "condition", "action", "citations_required",
                    "uncertainty_required", "presentation",
                )}
                identifier = digest(("policy-mumbrane/1", row["source_sha256"], span, base,
                                     row["compiler_sha256"]))
                values.append(PolicyMumbrane(
                    identifier, row["source_id"], row["source_sha256"], span, **base,
                    compiler_sha256=row["compiler_sha256"],
                    mumbrane_sha256=digest((identifier, span, base)),
                ))
        return tuple(values)

    def reasoning_policy_mumbranes(
        self, generation_sha256: str | None = None,
    ) -> tuple[Any, ...]:
        """Reload immutable reasoning-policy rows from one pinned generation."""
        from .contracts import ReasoningPolicyMumbrane

        generation = generation_sha256 or self.active_generation
        if generation is None:
            return ()
        rows = self.connection.execute(
            """SELECT s.* FROM sources s JOIN generation_sources g ON g.source_id=s.source_id
               WHERE g.generation_sha256=? AND s.active=1 AND s.source_kind='reasoning_policy'
               ORDER BY s.source_id""", (generation,),
        ).fetchall()
        values = []
        for row in rows:
            manifest_path = self._artifact_path(row["manifest_path"])
            record = json.loads(manifest_path.read_text(encoding="utf-8"))
            self._verify_source_artifacts(record, manifest_path)
            source = SourceEnvelope(
                self._root_identity("tenant_id"), self._root_identity("reality_id"),
                row["source_id"], row["tier"], self._artifact_path(row["source_path"]).read_bytes(),
                row["source_sha256"], authority=float(row["authority"]),
                scope_id=row["scope_id"], kind="reasoning_policy",
            )
            for item in record.get("reasoning_policies", ()):
                span = SourceSpan(**item["span"])
                span.validate(source)
                values.append(ReasoningPolicyMumbrane(
                    str(item["mumbrane_id"]), str(item["source_id"]),
                    str(item["source_sha256"]), span, str(item["opcode"]),
                    item.get("selector"), float(item["factor"]), str(item["scope_id"]),
                    str(item["reality_id"]), str(item["compiler_sha256"]),
                    str(item["mumbrane_sha256"]),
                ))
        return tuple(sorted(values, key=lambda item: item.mumbrane_id))

    def evidence(self, session_id: str) -> tuple[dict[str, Any], ...]:
        rows = self.connection.execute(
            """SELECT e.source_id,e.source_sha256,e.active,k.evidence_kind
               FROM session_evidence e LEFT JOIN session_evidence_kinds k
               ON k.source_id=e.source_id WHERE e.session_id=? ORDER BY e.source_id""",
            (session_id,),
        ).fetchall()
        return tuple(dict(row) for row in rows)

    def session_evidence_counts(self, session_id: str) -> tuple[int, int]:
        rows = self.connection.execute(
            """SELECT k.evidence_kind,COUNT(*) AS count FROM session_evidence e
               JOIN session_evidence_kinds k ON k.source_id=e.source_id
               WHERE e.session_id=? AND e.active=1 GROUP BY k.evidence_kind""",
            (session_id,),
        ).fetchall()
        counts = {str(row["evidence_kind"]): int(row["count"]) for row in rows}
        return counts.get("assertion", 0), counts.get("preference", 0)

    def session_preferences(self, session_id: str) -> tuple[str, ...]:
        rows = self.connection.execute(
            """SELECT s.source_path FROM sources s JOIN session_evidence e
               ON e.source_id=s.source_id JOIN session_evidence_kinds k
               ON k.source_id=s.source_id WHERE e.session_id=? AND e.active=1
               AND k.evidence_kind='preference' ORDER BY s.source_id""",
            (session_id,),
        ).fetchall()
        return tuple(self._artifact_path(row["source_path"]).read_text(encoding="utf-8") for row in rows)

    def verify(self) -> dict[str, Any]:
        failures = []
        generation = self.active_generation
        root_sha256 = self.root_sha256
        if root_sha256 is None:
            failures.append("ROOT_MISSING")
        else:
            root_path = self.workspace / "roots" / f"{root_sha256}.json"
            try:
                if RootProgram.load(root_path).sha256 != root_sha256:
                    failures.append("ROOT_HASH_MISMATCH")
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                failures.append("ROOT_HASH_MISMATCH")
        row = self.connection.execute(
            "SELECT parent_sha256,manifest_path FROM generations WHERE generation_sha256=?",
            (generation,),
        ).fetchone()
        if row is None:
            failures.append("ACTIVE_GENERATION_MISSING")
        else:
            record = json.loads(self._artifact_path(row["manifest_path"]).read_text(encoding="utf-8"))
            actual = digest({key: value for key, value in record.items() if key != "generation_sha256"})
            if actual != generation:
                failures.append("GENERATION_HASH_MISMATCH")
            if row["parent_sha256"] is not None and self.connection.execute(
                "SELECT 1 FROM generations WHERE generation_sha256=?", (row["parent_sha256"],)
            ).fetchone() is None:
                failures.append("GENERATION_PARENT_MISSING")
            catalog_sources = tuple(str(item["source_id"]) for item in self.connection.execute(
                "SELECT source_id FROM generation_sources WHERE generation_sha256=? ORDER BY source_id",
                (generation,),
            ))
            if catalog_sources != tuple(record.get("sources", ())):
                failures.append("GENERATION_MEMBERSHIP_MISMATCH")
            active_sources = tuple(str(item["source_id"]) for item in self.connection.execute(
                "SELECT source_id FROM sources WHERE active=1 ORDER BY source_id"
            ))
            if active_sources != tuple(record.get("sources", ())):
                failures.append("ACTIVE_POINTER_MEMBERSHIP_MISMATCH")
        for source in self.connection.execute("SELECT * FROM sources WHERE active=1"):
            try:
                if _sha_file(self._artifact_path(source["source_path"])) != source["source_sha256"]:
                    raise ValueError("SOURCE_HASH_MISMATCH")
                manifest_path = self._artifact_path(source["manifest_path"])
                if digest(json.loads(manifest_path.read_text(encoding="utf-8"))) != manifest_path.stem:
                    raise ValueError("SOURCE_MANIFEST_HASH_MISMATCH")
                self._load_source(source)
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                failures.append(f"SOURCE_VERIFY_FAILED:{source['source_id']}")
        for result in self.connection.execute("SELECT * FROM results"):
            try:
                payload = json.loads(self._artifact_path(result["result_path"]).read_text(encoding="utf-8"))
                actual = digest({
                    key: value for key, value in payload.items() if key != "result_sha256"
                })
                response_path = self._artifact_path(result["response_path"])
                if (
                    actual != result["result_sha256"]
                    or not response_path.is_file()
                    or digest(json.loads(response_path.read_text(encoding="utf-8")))
                    != response_path.stem
                ):
                    raise ValueError("RESULT_HASH_MISMATCH")
            except (OSError, ValueError, KeyError, json.JSONDecodeError, TypeError):
                failures.append(f"RESULT_VERIFY_FAILED:{result['result_sha256']}")
        return {"verified": not failures, "generation_sha256": generation,
                "failure_codes": tuple(failures)}

    def replay(self, result_sha256: str) -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT result_path,response_path FROM results WHERE result_sha256=?", (result_sha256,)
        ).fetchone()
        if row is None:
            raise ValueError("SEALED_ARTIFACT_MISSING")
        result_path = self._artifact_path(row["result_path"])
        response_path = self._artifact_path(row["response_path"])
        result = json.loads(result_path.read_text(encoding="utf-8"))
        response = json.loads(response_path.read_text(encoding="utf-8"))
        if digest({key: value for key, value in result.items() if key != "result_sha256"}) != result_sha256:
            raise ValueError("REPLAY_HASH_MISMATCH")
        if digest(response) != response_path.stem:
            raise ValueError("REPLAY_HASH_MISMATCH")
        return {"result": result, "response": response, "verified": True}
