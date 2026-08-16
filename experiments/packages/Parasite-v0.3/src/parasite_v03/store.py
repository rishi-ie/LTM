"""Content-addressed base and session generations for Parasite 0.3."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from ltm.adapters import from_g1
from ltm.codec import pack_program as pack_fieldir
from ltm.compiler.contracts import CompilationResult, LatentCompilationArtifact, SourceEnvelope
from ltm.compiler.contracts import digest as compiler_digest
from ltm.compiler.writer import mumbrane_from_g1
from ltm.schema import SourceArchive, SourceArchiveRecord
from ltm_r2.codec import pack_program as pack_mumbrane
from topology_field_ir.codec import read_vector_sidecar

from .contracts import canonical, node_from, plain, relation_from


def _digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _evidence_generation(evidence: dict[str, Any]) -> str:
    # ponytail: sidecar paths are workspace-local; immutable hashes identify evidence across replay.
    stable = {
        tier: [{key: value for key, value in row.items() if key != "sidecar"} for row in rows]
        for tier, rows in (("primary", evidence.get("primary", [])), ("base", evidence.get("base", [])))
    }
    stable["sessions"] = {
        session_id: [{key: value for key, value in row.items() if key != "sidecar"} for row in rows]
        for session_id, rows in evidence.get("sessions", {}).items()
    }
    return _digest(("parasite-vector-evidence/1", {
        "primary": stable["primary"], "base": stable["base"], "sessions": stable["sessions"],
    }))


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    payload = value if isinstance(value, bytes) else canonical(value).encode()
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


class TopologyStore:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace)
        self.path = self.workspace / "state-v03.json"
        self.archive = self.workspace / "archive"
        self.generations = self.workspace / "generations"
        self.staging = self.workspace / "staging"
        for path in (self.workspace, self.archive, self.generations, self.staging):
            path.mkdir(parents=True, exist_ok=True)
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {
            "revision": "parasite-local/0.3",
            "root": None,
            "root_sha256": None,
            "checkpoint": None,
            "compiler_mode": "local",
            "m3_enrichment": "best_effort",
            "primary": None,
            "sources": {},
            "pending": {},
            "base": {"nodes": [], "relations": [], "generation": None},
            "sessions": {},
            "turns": {},
            "evidence": {"primary": [], "base": [], "sessions": {}},
            "root_history": [],
        }
        self.data.setdefault("evidence", {"primary": [], "base": [], "sessions": {}})
        self.data["evidence"].setdefault("primary", [])

    def write(self) -> None:
        _atomic(self.path, self.data)

    def initialize(self, *, root: dict, root_sha256: str, checkpoint: str, primary: dict,
                   compiler_mode: str = "local", m3_enrichment: str = "best_effort") -> None:
        if self.data["root"] is not None:
            raise ValueError("ALREADY_INITIALIZED")
        self.data.update(root=root, root_sha256=root_sha256, checkpoint=checkpoint, primary=primary,
                         compiler_mode=compiler_mode, m3_enrichment=m3_enrichment)
        self.data["root_history"].append(root_sha256)
        self.write()

    def _archive_envelope(self, envelope: SourceEnvelope, *, active: bool) -> None:
        target = self.archive / envelope.source_sha256
        if not target.exists():
            target.mkdir(parents=True)
            _atomic(target / "source.bin", envelope.content)
            _atomic(target / "source.json", {
                "source_id": envelope.source_id,
                "source_sha256": envelope.source_sha256,
                "encoding": envelope.encoding,
            })
        existing = self.data["sources"].get(envelope.source_id)
        if existing is not None and existing["source_sha256"] != envelope.source_sha256:
            raise ValueError("SOURCE_IDENTITY_CONFLICT")
        self.data["sources"][envelope.source_id] = {
            "tenant_id": envelope.tenant_id,
            "reality_id": envelope.reality_id,
            "source_id": envelope.source_id,
            "source_sha256": envelope.source_sha256,
            "tier": envelope.tier,
            "session_id": envelope.session_id,
            "scope_id": envelope.scope_id,
            "valid_from": envelope.valid_from,
            "valid_to": envelope.valid_to,
            "authority": envelope.authority,
            "encoding": envelope.encoding,
            "active": active or bool(existing and existing.get("active")),
        }
        if existing and "artifact" in existing:
            self.data["sources"][envelope.source_id]["artifact"] = existing["artifact"]

    def envelope(self, source_id: str) -> SourceEnvelope:
        row = self.data["sources"][source_id]
        content = (self.archive / row["source_sha256"] / "source.bin").read_bytes()
        return SourceEnvelope(
            row["tenant_id"], row["reality_id"], row["source_id"], row["tier"], content,
            row["source_sha256"], row["session_id"], row["scope_id"], row["valid_from"],
            row["valid_to"], row["authority"], row["encoding"],
        )

    def active_envelopes(self) -> tuple[SourceEnvelope, ...]:
        return tuple(self.envelope(source_id) for source_id, row in sorted(self.data["sources"].items()) if row["active"])

    @staticmethod
    def _candidate(result: CompilationResult) -> dict[str, Any]:
        return {
            "revision": result.revision,
            "transaction_id": result.transaction_id,
            "source_sha256": result.source_sha256,
            "root_sha256": result.root_sha256,
            "compiler_fingerprint": result.compiler_fingerprint,
            "backend_fingerprint": result.backend_fingerprint,
            "candidate_fingerprint": result.candidate_fingerprint,
            "topology_fingerprint": result.topology_fingerprint,
            "persistence_fingerprint": result.persistence_fingerprint,
            "nodes": plain(result.nodes),
            "relations": plain(result.relations),
            "persistent_nodes": plain(result.persistent_nodes),
            "persistent_relations": plain(result.persistent_relations),
            "disposition": result.disposition,
            "opaque_spans": result.opaque_spans,
            "unresolved": result.unresolved,
            "ledger": plain(result.ledger),
            "certificate": plain(result.certificate),
            "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
            "certificate_fingerprint": result.certificate.fingerprint if result.certificate else None,
        }

    def _assert_artifact(self, envelope: SourceEnvelope, result: CompilationResult) -> None:
        if not result.activation_eligible or result.certificate is None or not result.certificate.valid or result.ledger is None:
            raise ValueError("COMPILATION_NOT_ACTIVATION_ELIGIBLE")
        if result.source_sha256 != envelope.source_sha256 or result.root_sha256 != self.data["root_sha256"]:
            raise ValueError("COMPILATION_AUTHORITY_MISMATCH")
        if result.certificate.root_sha256 != result.root_sha256 or result.certificate.candidate_fingerprint != result.candidate_fingerprint:
            raise ValueError("VALIDATION_CERTIFICATE_MISMATCH")
        if compiler_digest((result.nodes, result.relations)) != result.topology_fingerprint:
            raise ValueError("TOPOLOGY_FINGERPRINT_MISMATCH")
        if result.certificate.topology_fingerprint != result.topology_fingerprint:
            raise ValueError("CERTIFIED_TOPOLOGY_MISMATCH")
        if (compiler_digest((result.persistent_nodes, result.persistent_relations)) !=
                result.persistence_fingerprint or
                result.certificate.persistence_fingerprint != result.persistence_fingerprint):
            raise ValueError("CERTIFIED_PERSISTENCE_MISMATCH")
        if (result.ledger.source_sha256, result.ledger.root_sha256, result.ledger.backend_fingerprint) != (
            result.source_sha256, result.root_sha256, result.backend_fingerprint
        ):
            raise ValueError("EVIDENCE_LEDGER_AUTHORITY_MISMATCH")
        expected_transaction = compiler_digest(("compilation-transaction/2", result.source_sha256,
                                                result.root_sha256, result.compiler_fingerprint,
                                                result.topology_fingerprint,
                                                result.persistence_fingerprint,
                                                result.ledger.fingerprint))
        if expected_transaction != result.transaction_id:
            raise ValueError("COMPILATION_TRANSACTION_MISMATCH")

    def _archive_artifact(self, envelope: SourceEnvelope, result: CompilationResult, *, bind: bool = True) -> None:
        target = self.archive / envelope.source_sha256 / "compilations"
        _atomic(target / f"{result.transaction_id}.json", self._candidate(result))
        if bind:
            self.data["sources"][envelope.source_id]["artifact"] = {
                "transaction_id": result.transaction_id,
                "compiler_fingerprint": result.compiler_fingerprint,
                "backend_fingerprint": result.backend_fingerprint,
                "candidate_fingerprint": result.candidate_fingerprint,
                "topology_fingerprint": result.topology_fingerprint,
                "persistence_fingerprint": result.persistence_fingerprint,
                "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
                "certificate_fingerprint": result.certificate.fingerprint if result.certificate else None,
            }

    @staticmethod
    def _vector_refs(result: LatentCompilationArtifact):
        seen = set()
        for mumbrane in result.bundle.mumbranes:
            for ref in (mumbrane.address_vector, mumbrane.content_vector,
                        *(slot.vector for slot in mumbrane.slots),
                        *(mention.address_vector for mention in mumbrane.mentions)):
                key = (ref.sidecar_sha256, ref.row_index, ref.row_sha256)
                if key not in seen:
                    seen.add(key)
                    yield ref

    def _assert_vector_artifact(self, envelope: SourceEnvelope,
                                result: LatentCompilationArtifact) -> None:
        if not result.evidence_eligible or result.bundle is None or result.certificate is None:
            raise ValueError("VECTOR_COMPILATION_NOT_EVIDENCE_ELIGIBLE")
        if result.source_sha256 != envelope.source_sha256 or result.root_sha256 != self.data["root_sha256"]:
            raise ValueError("VECTOR_COMPILATION_AUTHORITY_MISMATCH")
        if (result.bundle.source_sha256 != envelope.source_sha256 or
                result.bundle.root_sha256 != result.root_sha256 or
                result.certificate.bundle_fingerprint != result.bundle.fingerprint or
                result.certificate.sidecar_sha256 != result.bundle.sidecar_sha256):
            raise ValueError("VECTOR_CERTIFICATE_MISMATCH")
        path = Path(result.sidecar_path)
        if not path.is_file():
            raise ValueError("VECTOR_SIDECAR_MISSING")
        for ref in self._vector_refs(result):
            if ref.sidecar_sha256 != result.bundle.sidecar_sha256:
                raise ValueError("VECTOR_SIDECAR_REFERENCE_MISMATCH")
            read_vector_sidecar(path, ref.sidecar_sha256, ref.row_index, ref.row_sha256)

    def _archive_vector_artifact(self, envelope: SourceEnvelope,
                                 result: LatentCompilationArtifact) -> dict[str, Any]:
        self._assert_vector_artifact(envelope, result)
        target = self.archive / envelope.source_sha256 / "latent" / result.bundle.fingerprint
        _atomic(target / "vectors.f32", Path(result.sidecar_path).read_bytes())
        record = {
            "revision": result.revision,
            "source_sha256": result.source_sha256,
            "root_sha256": result.root_sha256,
            "compiler_fingerprint": result.compiler_fingerprint,
            "backend_fingerprint": result.backend_fingerprint,
            "bundle_fingerprint": result.bundle.fingerprint,
            "bundle": plain(result.bundle),
            "certificate": plain(result.certificate),
            "certificate_fingerprint": result.certificate.fingerprint,
            "ledger": plain(result.ledger),
            "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
            "sidecar": str(target / "vectors.f32"),
            "sidecar_sha256": result.bundle.sidecar_sha256,
        }
        _atomic(target / "manifest.json", record)
        return record

    def _commit_evidence_record(self, envelope: SourceEnvelope, record: dict[str, Any]) -> dict[str, Any]:
        evidence = self.data["evidence"]
        rows = (evidence["primary"] if envelope.tier == "primary" else
                evidence["base"] if envelope.tier == "weight" else
                evidence["sessions"].setdefault(envelope.session_id, []))
        identity = record["bundle_fingerprint"]
        if not any(item["bundle_fingerprint"] == identity for item in rows):
            rows.append({key: record[key] for key in (
                "source_sha256", "root_sha256", "bundle_fingerprint", "manifest_sha256",
                "sidecar", "sidecar_sha256", "mumbranes", "relations", "identities")})
            rows.sort(key=lambda item: item["bundle_fingerprint"])
        generation = _evidence_generation(evidence)
        evidence["generation"] = generation
        return {"disposition": "evidence_committed", "bundle_fingerprint": identity,
                "evidence_generation": generation}

    def preview_evidence(self, envelope: SourceEnvelope,
                         result: LatentCompilationArtifact) -> str:
        if envelope.tier != "weight":
            raise ValueError("VECTOR_PREVIEW_REQUIRES_WEIGHT")
        self._archive_envelope(envelope, active=False)
        archived = self._archive_vector_artifact(envelope, result)
        token = _digest(("parasite-v03-vector-preview", envelope.source_id,
                         archived["bundle_fingerprint"], self.data["root_sha256"]))
        self.data["pending"][token] = {
            "kind": "vector", "source_id": envelope.source_id,
            "root_sha256": self.data["root_sha256"], "vector": archived,
        }
        self.write()
        return token

    def commit_evidence(self, envelope: SourceEnvelope,
                        result: LatentCompilationArtifact) -> dict[str, Any]:
        if envelope.tier != "secondary":
            raise ValueError("VECTOR_EVIDENCE_REQUIRES_SECONDARY")
        previous = copy.deepcopy(self.data)
        try:
            self._archive_envelope(envelope, active=False)
            archived = self._archive_vector_artifact(envelope, result)
            row = {
                **archived,
                "manifest_sha256": result.bundle.manifest_sha256,
                "mumbranes": len(result.bundle.mumbranes),
                "relations": len(result.bundle.relations),
                "identities": len(result.bundle.identities),
            }
            receipt = self._commit_evidence_record(envelope, row)
            self.data["sources"][envelope.source_id]["active"] = True
            self.data["sources"][envelope.source_id]["evidence_artifact"] = {
                "bundle_fingerprint": result.bundle.fingerprint,
                "certificate_fingerprint": result.certificate.fingerprint,
            }
            self.write()
            return receipt
        except Exception:
            self.data = previous
            raise

    def commit_primary_evidence(self, envelope: SourceEnvelope,
                                result: LatentCompilationArtifact) -> dict[str, Any]:
        if envelope.tier != "primary":
            raise ValueError("VECTOR_PRIMARY_EVIDENCE_REQUIRED")
        previous = copy.deepcopy(self.data)
        try:
            self._archive_envelope(envelope, active=False)
            archived = self._archive_vector_artifact(envelope, result)
            row = {
                **archived,
                "manifest_sha256": result.bundle.manifest_sha256,
                "mumbranes": len(result.bundle.mumbranes),
                "relations": len(result.bundle.relations),
                "identities": len(result.bundle.identities),
            }
            receipt = self._commit_evidence_record(envelope, row)
            self.data["sources"][envelope.source_id]["active"] = True
            self.data["sources"][envelope.source_id]["evidence_artifact"] = {
                "bundle_fingerprint": result.bundle.fingerprint,
                "certificate_fingerprint": result.certificate.fingerprint,
            }
            self.write()
            return receipt
        except Exception:
            self.data = previous
            raise

    def replace_vector_root(self, *, root: dict[str, Any], root_sha256: str,
                            checkpoint: str,
                            compiled: tuple[tuple[SourceEnvelope, LatentCompilationArtifact], ...]) -> dict[str, Any]:
        """Atomically rebind immutable sources to freshly projected vector bundles."""
        previous = copy.deepcopy(self.data)
        try:
            archived = []
            for envelope, result in compiled:
                if not result.evidence_eligible:
                    raise ValueError("ROOT_RECOMPILE_CONTAINS_INVALID_VECTOR_ARTIFACT")
                # Validate against the incoming Root without weakening the shared validator.
                if result.root_sha256 != root_sha256 or result.bundle.root_sha256 != root_sha256:
                    raise ValueError("ROOT_RECOMPILE_VECTOR_AUTHORITY_MISMATCH")
                for ref in self._vector_refs(result):
                    read_vector_sidecar(Path(result.sidecar_path), ref.sidecar_sha256,
                                        ref.row_index, ref.row_sha256)
                target = self.archive / envelope.source_sha256 / "latent" / result.bundle.fingerprint
                _atomic(target / "vectors.f32", Path(result.sidecar_path).read_bytes())
                record = {
                    "revision": result.revision,
                    "source_sha256": result.source_sha256,
                    "root_sha256": result.root_sha256,
                    "compiler_fingerprint": result.compiler_fingerprint,
                    "backend_fingerprint": result.backend_fingerprint,
                    "bundle_fingerprint": result.bundle.fingerprint,
                    "bundle": plain(result.bundle),
                    "certificate": plain(result.certificate),
                    "certificate_fingerprint": result.certificate.fingerprint,
                    "ledger": plain(result.ledger),
                    "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
                    "sidecar": str(target / "vectors.f32"),
                    "sidecar_sha256": result.bundle.sidecar_sha256,
                }
                _atomic(target / "manifest.json", record)
                archived.append((envelope, result, record))
            self.data.update(root=root, root_sha256=root_sha256, checkpoint=checkpoint)
            self.data["root_history"].append(root_sha256)
            self.data["evidence"] = {"primary": [], "base": [], "sessions": {}}
            for envelope, result, record in archived:
                row = {
                    **record,
                    "manifest_sha256": result.bundle.manifest_sha256,
                    "mumbranes": len(result.bundle.mumbranes),
                    "relations": len(result.bundle.relations),
                    "identities": len(result.bundle.identities),
                }
                self._commit_evidence_record(envelope, row)
                self.data["sources"][envelope.source_id]["active"] = True
                self.data["sources"][envelope.source_id]["evidence_artifact"] = {
                    "bundle_fingerprint": result.bundle.fingerprint,
                    "certificate_fingerprint": result.certificate.fingerprint,
                }
            self.data["pending"] = {}
            self.write()
            return {"disposition": "root_recompiled", "root_sha256": root_sha256,
                    "sources": len(compiled),
                    "evidence_generation": self.data["evidence"].get("generation")}
        except Exception:
            self.data = previous
            raise

    def preview(self, envelope: SourceEnvelope, result: CompilationResult) -> str:
        self._assert_artifact(envelope, result)
        self._archive_envelope(envelope, active=False)
        self._archive_artifact(envelope, result, bind=False)
        token = _digest(("parasite-v03-preview", envelope.source_id, result.transaction_id, self.data["root_sha256"]))
        self.data["pending"][token] = {
            "source_id": envelope.source_id,
            "root_sha256": self.data["root_sha256"],
            "candidate": self._candidate(result),
        }
        self.write()
        return token

    def confirm(self, token: str) -> dict[str, Any]:
        previous = copy.deepcopy(self.data)
        pending = self.data["pending"].get(token)
        if pending is None or pending["root_sha256"] != self.data["root_sha256"]:
            raise ValueError("CONFIRMATION_TOKEN_INVALID_OR_STALE")
        if pending.get("kind") == "vector":
            envelope = self.envelope(pending["source_id"])
            record = pending["vector"]
            path = Path(record["sidecar"])
            if (record["root_sha256"] != self.data["root_sha256"] or
                    record["source_sha256"] != envelope.source_sha256 or not path.is_file() or
                    hashlib.sha256(path.read_bytes()).hexdigest() != record["sidecar_sha256"]):
                raise ValueError("VECTOR_CONFIRMATION_ARTIFACT_MISMATCH")
            try:
                row = {
                    **record,
                    "manifest_sha256": record["bundle"]["manifest_sha256"],
                    "mumbranes": len(record["bundle"]["mumbranes"]),
                    "relations": len(record["bundle"]["relations"]),
                    "identities": len(record["bundle"]["identities"]),
                }
                receipt = self._commit_evidence_record(envelope, row)
                self.data["sources"][envelope.source_id]["active"] = True
                self.data["sources"][envelope.source_id]["evidence_artifact"] = {
                    "bundle_fingerprint": record["bundle_fingerprint"],
                    "certificate_fingerprint": record["certificate_fingerprint"],
                }
                del self.data["pending"][token]
                self.write()
                return receipt
            except Exception:
                self.data = previous
                raise
        envelope = self.envelope(pending["source_id"])
        result = pending["candidate"]
        certificate = result.get("certificate") or {}
        if result.get("root_sha256") != self.data["root_sha256"] or result.get("source_sha256") != envelope.source_sha256:
            raise ValueError("CONFIRMATION_ARTIFACT_MISMATCH")
        if not certificate.get("valid") or certificate.get("topology_fingerprint") != result.get("topology_fingerprint"):
            raise ValueError("CONFIRMATION_CERTIFICATE_INVALID")
        if compiler_digest(certificate) != result.get("certificate_fingerprint") or compiler_digest(
            result.get("ledger") or {}
        ) != result.get("ledger_fingerprint"):
            raise ValueError("CONFIRMATION_EVIDENCE_FINGERPRINT_MISMATCH")
        expected_transaction = compiler_digest(("compilation-transaction/2", result["source_sha256"],
                                                result["root_sha256"], result["compiler_fingerprint"],
                                                result["topology_fingerprint"],
                                                result["persistence_fingerprint"],
                                                result["ledger_fingerprint"]))
        if expected_transaction != result.get("transaction_id"):
            raise ValueError("CONFIRMATION_TRANSACTION_MISMATCH")
        full_nodes = tuple(node_from(row) for row in result["nodes"])
        full_relations = tuple(relation_from(row) for row in result["relations"])
        if compiler_digest((full_nodes, full_relations)) != result["topology_fingerprint"]:
            raise ValueError("CONFIRMATION_TOPOLOGY_FINGERPRINT_MISMATCH")
        persistent_nodes = tuple(node_from(row) for row in result["persistent_nodes"])
        persistent_relations = tuple(relation_from(row) for row in result["persistent_relations"])
        if compiler_digest((persistent_nodes, persistent_relations)) != result["persistence_fingerprint"] or \
           certificate.get("persistence_fingerprint") != result["persistence_fingerprint"]:
            raise ValueError("CONFIRMATION_PERSISTENCE_FINGERPRINT_MISMATCH")
        self.data["sources"][envelope.source_id]["artifact"] = {
            key: result.get(key) for key in ("transaction_id", "compiler_fingerprint",
                                             "backend_fingerprint", "candidate_fingerprint",
                                             "topology_fingerprint", "persistence_fingerprint")
        }
        self.data["sources"][envelope.source_id]["artifact"].update({
            "ledger_fingerprint": result.get("ledger_fingerprint"),
            "certificate_fingerprint": result.get("certificate_fingerprint"),
        })
        try:
            receipt = self._commit_rows(
                envelope,
                persistent_nodes,
                persistent_relations,
            )
            self.data["sources"][envelope.source_id]["active"] = True
            del self.data["pending"][token]
            self.write()
        except Exception:
            self.data = previous
            raise
        return receipt

    def commit_secondary(self, envelope: SourceEnvelope, result: CompilationResult) -> dict[str, Any]:
        previous = copy.deepcopy(self.data)
        self._assert_artifact(envelope, result)
        try:
            self._archive_envelope(envelope, active=False)
            self._archive_artifact(envelope, result)
            receipt = self._commit_rows(envelope, result.persistent_nodes, result.persistent_relations)
            self.data["sources"][envelope.source_id]["active"] = True
            self.write()
        except Exception:
            self.data = previous
            raise
        return receipt

    @staticmethod
    def _merge(current: tuple, incoming: tuple, identity: str) -> tuple:
        rows = {getattr(row, identity): row for row in current}
        for row in incoming:
            key = getattr(row, identity)
            if key in rows and rows[key] != row:
                raise ValueError("SEMANTIC_IDENTITY_CONFLICT")
            rows[key] = row
        return tuple(sorted(rows.values(), key=lambda row: getattr(row, identity)))

    def topology(self, session_id: str | None = None) -> tuple[tuple, tuple]:
        base = self.data["base"]
        nodes = tuple(node_from(row) for row in base["nodes"])
        relations = tuple(relation_from(row) for row in base["relations"])
        if session_id and session_id in self.data["sessions"]:
            overlay = self.data["sessions"][session_id]
            nodes = self._merge(nodes, tuple(node_from(row) for row in overlay["nodes"]), "node_id")
            relations = self._merge(relations, tuple(relation_from(row) for row in overlay["relations"]), "relation_id")
        return nodes, relations

    def _commit_rows(self, envelope: SourceEnvelope, incoming_nodes: tuple, incoming_relations: tuple) -> dict[str, Any]:
        if envelope.tier == "weight":
            partition = self.data["base"]
            session_id = None
        else:
            session_id = envelope.session_id
            if not session_id:
                raise ValueError("SECONDARY_SESSION_REQUIRED")
            partition = self.data["sessions"].get(session_id, {"nodes": [], "relations": [], "generation": None})
        current_nodes = tuple(node_from(row) for row in partition["nodes"])
        current_relations = tuple(relation_from(row) for row in partition["relations"])
        nodes = self._merge(current_nodes, incoming_nodes, "node_id")
        relations = self._merge(current_relations, incoming_relations, "relation_id")
        material_nodes, material_relations = nodes, relations
        if session_id is not None:
            base_nodes = tuple(node_from(row) for row in self.data["base"]["nodes"])
            base_relations = tuple(relation_from(row) for row in self.data["base"]["relations"])
            material_nodes = self._merge(base_nodes, nodes, "node_id")
            material_relations = self._merge(base_relations, relations, "relation_id")
        generation = self._materialize(material_nodes, material_relations, session_id=session_id)
        updated = {"nodes": plain(nodes), "relations": plain(relations), "generation": generation}
        if session_id is None:
            self.data["base"] = updated
        else:
            self.data["sessions"][session_id] = updated
        return {"disposition": "committed", "generation": generation, "nodes": len(nodes), "relations": len(relations), "session_id": session_id}

    def _source_archive(self, nodes: tuple, relations: tuple) -> tuple[tuple[str, str], ...]:
        source_ids = {item.source_id for node in nodes for item in node.provenance}
        source_ids.update(item.source_id for relation in relations for item in relation.provenance)
        return tuple((source_id, self.envelope(source_id).text) for source_id in sorted(source_ids) if source_id in self.data["sources"])

    def _materialize(self, nodes: tuple, relations: tuple, *, session_id: str | None) -> str:
        source_rows = self._source_archive(nodes, relations)
        mumbrane = mumbrane_from_g1(nodes, relations, source_rows)
        fieldir, generated = from_g1(nodes, relations)
        records = tuple(SourceArchiveRecord(source_id, text, hashlib.sha256(text.encode()).hexdigest()) for source_id, text in source_rows)
        archive = SourceArchive(records, generated.node_attributes, generated.surface_claims)
        source_ids = tuple(source_id for source_id, _ in source_rows)
        artifacts = tuple((source_id, self.data["sources"].get(source_id, {}).get("artifact"))
                          for source_id in source_ids)
        generation = _digest({"root": self.data["root_sha256"], "session": session_id,
                              "mumbrane": mumbrane.substrate_sha256, "artifacts": artifacts})
        destination = self.generations / ("base" if session_id is None else _digest(session_id)[:24]) / generation
        if destination.exists():
            return generation
        stage = self.staging / generation
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir(parents=True)
        mumbrane_manifest = pack_mumbrane(stage / "mumbrane", mumbrane)
        fieldir_manifest = pack_fieldir(stage / "fieldir", fieldir, archive)
        _atomic(stage / "generation.json", {
            "generation": generation,
            "root_sha256": self.data["root_sha256"],
            "session_id": session_id,
            "mumbrane_sha256": mumbrane.substrate_sha256,
            "fieldir_sha256": fieldir_manifest.semantic_sha256,
            "mumbrane_manifest_sha256": _digest(mumbrane_manifest),
            "compiler_artifacts": artifacts,
        })
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage, destination)
        return generation

    def replace_for_root(
        self,
        *,
        root: dict,
        root_sha256: str,
        checkpoint: str,
        compiled: tuple[tuple[SourceEnvelope, CompilationResult], ...],
    ) -> dict[str, Any]:
        old_root = self.data["root_sha256"]
        previous = copy.deepcopy(self.data)
        if any(not result.activation_eligible for _envelope, result in compiled):
            raise ValueError("ROOT_RECOMPILE_CONTAINS_UNCERTIFIED_ARTIFACT")
        self.data.update(root=root, root_sha256=root_sha256, checkpoint=checkpoint)
        base_nodes = ()
        base_relations = ()
        sessions: dict[str, dict[str, Any]] = {}
        try:
            for envelope, result in compiled:
                self._assert_artifact(envelope, result)
                self._archive_envelope(envelope, active=True)
                self._archive_artifact(envelope, result)
                if envelope.tier == "weight":
                    base_nodes = self._merge(base_nodes, result.persistent_nodes, "node_id")
                    base_relations = self._merge(base_relations, result.persistent_relations, "relation_id")
                elif envelope.session_id:
                    row = sessions.setdefault(envelope.session_id, {"nodes": (), "relations": ()})
                    row["nodes"] = self._merge(row["nodes"], result.persistent_nodes, "node_id")
                    row["relations"] = self._merge(row["relations"], result.persistent_relations, "relation_id")
            self.data["base"] = {"nodes": plain(base_nodes), "relations": plain(base_relations), "generation": self._materialize(base_nodes, base_relations, session_id=None)}
            self.data["sessions"] = {}
            for session_id, row in sorted(sessions.items()):
                material_nodes = self._merge(base_nodes, row["nodes"], "node_id")
                material_relations = self._merge(base_relations, row["relations"], "relation_id")
                self.data["sessions"][session_id] = {"nodes": plain(row["nodes"]), "relations": plain(row["relations"]), "generation": self._materialize(material_nodes, material_relations, session_id=session_id)}
            active_sources = {envelope.source_id for envelope, _result in compiled}
            for source_id, row in self.data["sources"].items():
                row["active"] = source_id in active_sources
            self.data["root_history"].append(root_sha256)
            self.data["pending"] = {}
            self.write()
        except Exception:
            self.data = previous
            raise
        return {"disposition": "activated", "old_root": old_root, "root_sha256": root_sha256, "sources": len(compiled)}

    def clear_session(self, session_id: str) -> None:
        self.data["sessions"].pop(session_id, None)
        self.data["evidence"]["sessions"].pop(session_id, None)
        self.data["evidence"]["generation"] = _evidence_generation(self.data["evidence"])
        for row in self.data["sources"].values():
            if row["session_id"] == session_id:
                row["active"] = False
        self.write()
