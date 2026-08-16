"""Small content-addressed store for the bounded v19 field."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..contracts import MutationReceipt, SourceEnvelope, SourceSpan, canonical, digest
from .compiler import CompiledSource, compile_source
from .contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    FieldGeneration,
    OpaqueEvidence,
    Provenance,
    SignedLiteral,
)


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def _span(value: dict[str, Any]) -> SourceSpan:
    return SourceSpan(
        int(value["char_start"]),
        int(value["char_end"]),
        int(value["byte_start"]),
        int(value["byte_end"]),
        str(value["text"]),
    )


def _literal(value: dict[str, Any]) -> SignedLiteral:
    return SignedLiteral(str(value["atom_id"]), int(value["polarity"]))


def field_from_dict(value: dict[str, Any]) -> FieldGeneration:
    return FieldGeneration(
        str(value["generation_sha256"]),
        value["parent_sha256"],
        str(value["root_sha256"]),
        str(value["compiler_sha256"]),
        tuple(
            FieldAtom(
                str(item["atom_id"]),
                str(item["predicate"]),
                tuple(item["arguments"]),
                str(item["sort"]),
                str(item["canonical_text"]),
            )
            for item in value["atoms"]
        ),
        tuple(
            FieldFactor(
                str(item["factor_id"]),
                str(item["operator"]),
                tuple(_literal(row) for row in item["inputs"]),
                _literal(item["outcome"]),
                str(item["source_id"]),
                str(item["source_sha256"]),
                str(item["independent_source_key"]),
                float(item["authority"]),
                float(item["confidence"]),
                float(item["base_weight"]),
                str(item["reality_id"]),
                str(item["scope_id"]),
                item["valid_from"],
                item["valid_to"],
                str(item["provenance_id"]),
            )
            for item in value["factors"]
        ),
        tuple((str(row[0]), tuple(row[1])) for row in value["contexts"]),
        tuple(
            Provenance(
                str(item["provenance_id"]),
                str(item["source_id"]),
                str(item["source_sha256"]),
                str(item["record_type"]),
                str(item["record_id"]),
                _span(item["span"]),
            )
            for item in value["provenance"]
        ),
        tuple((str(row[0]), tuple(row[1])) for row in value["source_groups"]),
        tuple(value["active_source_ids"]),
        tuple(value["tombstoned_source_ids"]),
        tuple(
            OpaqueEvidence(
                str(item["source_id"]),
                str(item["source_sha256"]),
                _span(item["span"]),
                str(item["reason"]),
            )
            for item in value["opaque_evidence"]
        ),
        (),
    )


def compiled_from_dict(value: dict[str, Any]) -> CompiledSource:
    return CompiledSource(
        str(value["disposition"]),
        tuple(
            FieldAtom(
                str(item["atom_id"]),
                str(item["predicate"]),
                tuple(item["arguments"]),
                str(item["sort"]),
                str(item["canonical_text"]),
            )
            for item in value["atoms"]
        ),
        tuple(
            FieldFactor(
                str(item["factor_id"]),
                str(item["operator"]),
                tuple(_literal(row) for row in item["inputs"]),
                _literal(item["outcome"]),
                str(item["source_id"]),
                str(item["source_sha256"]),
                str(item["independent_source_key"]),
                float(item["authority"]),
                float(item["confidence"]),
                float(item["base_weight"]),
                str(item["reality_id"]),
                str(item["scope_id"]),
                item["valid_from"],
                item["valid_to"],
                str(item["provenance_id"]),
            )
            for item in value["factors"]
        ),
        tuple(
            Provenance(
                str(item["provenance_id"]),
                str(item["source_id"]),
                str(item["source_sha256"]),
                str(item["record_type"]),
                str(item["record_id"]),
                _span(item["span"]),
            )
            for item in value["provenance"]
        ),
        tuple(
            OpaqueEvidence(
                str(item["source_id"]),
                str(item["source_sha256"]),
                _span(item["span"]),
                str(item["reason"]),
            )
            for item in value["opaque_evidence"]
        ),
        str(value["compiler_sha256"]),
        str(value["evidence_sha256"]),
    )


class BEAStore:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace).resolve()
        self.root_dir = self.workspace / "bea"
        self.root: BEARoot | None = None
        root_path = self.root_dir / "root.json"
        if root_path.is_file():
            self.root = BEARoot.load(root_path)

    @contextlib.contextmanager
    def _writer(self) -> Iterator[None]:
        self.root_dir.mkdir(parents=True, exist_ok=True)
        lock = self.root_dir / "field.lock"
        lock.touch(exist_ok=True)
        with lock.open("r+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    @property
    def active_generation_sha256(self) -> str | None:
        path = self.root_dir / "active.json"
        return (
            None if not path.is_file() else str(json.loads(path.read_text())["generation_sha256"])
        )

    def init(self, root: BEARoot) -> MutationReceipt:
        with self._writer():
            if (self.root_dir / "root.json").exists():
                raise ValueError("ROOT_ALREADY_INITIALIZED")
            _atomic(self.root_dir / "root.json", root)
            self.root = root
            field = self._materialize((), (), None)
            self._publish(field)
            return MutationReceipt(
                "initialized",
                "init",
                None,
                field.generation_sha256,
                (root.sha256, field.generation_sha256),
            )

    def _descriptor(self, source: SourceEnvelope) -> dict[str, Any]:
        archive = self.root_dir / "archive" / f"{source.source_sha256}.bin"
        archive.parent.mkdir(parents=True, exist_ok=True)
        if not archive.exists():
            temporary = archive.with_name(f".{archive.name}.{os.getpid()}.tmp")
            temporary.write_bytes(source.source_bytes)
            os.replace(temporary, archive)
        return {
            "tenant_id": source.tenant_id,
            "reality_id": source.reality_id,
            "source_id": source.source_id,
            "tier": source.tier,
            "source_sha256": source.source_sha256,
            "media_type": source.media_type,
            "origin": source.origin,
            "authority": source.authority,
            "scope_id": source.scope_id,
            "valid_from": source.valid_from,
            "valid_to": source.valid_to,
            "session_id": source.session_id,
            "kind": source.kind,
            "document_anchor_text": source.document_anchor_text,
            "archive_path": str(archive),
        }

    def _compiled_descriptor(
        self, source: SourceEnvelope, compiled: CompiledSource
    ) -> dict[str, Any]:
        artifact = {
            "revision": "compiled-source/2",
            "source_id": source.source_id,
            "source_sha256": source.source_sha256,
            "compiler_sha256": compiled.compiler_sha256,
            "evidence_sha256": compiled.evidence_sha256,
            "disposition": compiled.disposition,
            "atoms": compiled.atoms,
            "factors": compiled.factors,
            "provenance": compiled.provenance,
            "opaque_evidence": compiled.opaque_evidence,
        }
        artifact_sha256 = digest(artifact)
        path = self.root_dir / "compiled" / f"{artifact_sha256}.json"
        if not path.exists():
            _atomic(path, artifact)
        return {"compiled_sha256": artifact_sha256, "compiled_path": str(path)}

    @staticmethod
    def _envelope(value: dict[str, Any]) -> SourceEnvelope:
        payload = Path(value["archive_path"]).read_bytes()
        return SourceEnvelope(
            str(value["tenant_id"]),
            str(value["reality_id"]),
            str(value["source_id"]),
            str(value["tier"]),
            payload,
            str(value["source_sha256"]),
            str(value["media_type"]),
            str(value["origin"]),
            float(value["authority"]),
            str(value["scope_id"]),
            value["valid_from"],
            value["valid_to"],
            value["session_id"],
            str(value["kind"]),
            value["document_anchor_text"],
        )

    def _active_descriptors(self) -> tuple[dict[str, Any], ...]:
        generation = self.load_generation()
        rows = []
        for source_id in generation.active_source_ids:
            path = self.root_dir / "sources" / f"{source_id}.json"
            rows.append(json.loads(path.read_text(encoding="utf-8")))
        return tuple(rows)

    def _materialize(
        self,
        descriptors: tuple[dict[str, Any], ...],
        tombstones: tuple[str, ...],
        parent: str | None,
    ) -> FieldGeneration:
        if self.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        atoms: dict[str, FieldAtom] = {}
        factors: dict[str, FieldFactor] = {}
        provenance: list[Provenance] = []
        opaque: list[OpaqueEvidence] = []
        compiler_hashes = []
        for descriptor in sorted(descriptors, key=lambda item: item["source_id"]):
            artifact = json.loads(Path(descriptor["compiled_path"]).read_text(encoding="utf-8"))
            if (
                digest(artifact) != descriptor["compiled_sha256"]
                or artifact.get("revision") != "compiled-source/2"
            ):
                raise ValueError("COMPILED_SOURCE_HASH_MISMATCH")
            compiled = compiled_from_dict(artifact)
            compiler_hashes.append(compiled.compiler_sha256)
            for atom in compiled.atoms:
                previous = atoms.setdefault(atom.atom_id, atom)
                if previous != atom:
                    raise ValueError("BEA_ATOM_IDENTITY_CONFLICT")
            for factor in compiled.factors:
                if factor.factor_id in factors:
                    raise ValueError("BEA_FACTOR_IDENTITY_CONFLICT")
                factors[factor.factor_id] = factor
            provenance.extend(compiled.provenance)
            opaque.extend(compiled.opaque_evidence)
        if len(atoms) > self.root.maximum_atoms or len(factors) > self.root.maximum_factors:
            raise ValueError("BEA_FIELD_LIMIT_EXCEEDED")
        atom_ids = set(atoms)
        if any(
            ({item.atom_id for item in factor.inputs} | {factor.outcome.atom_id}) - atom_ids
            for factor in factors.values()
        ):
            raise ValueError("BEA_DANGLING_FACTOR_REFERENCE")
        factor_rows = tuple(sorted(factors.values(), key=lambda item: item.factor_id))
        groups = tuple(
            (
                source_id,
                tuple(
                    item.factor_id
                    for item in factor_rows
                    if item.independent_source_key == source_id
                ),
            )
            for source_id in sorted({item.independent_source_key for item in factor_rows})
        )
        contexts = tuple(
            sorted(
                {
                    (
                        "factor",
                        (
                            item.factor_id,
                            item.reality_id,
                            item.scope_id,
                            item.valid_from,
                            item.valid_to,
                        ),
                    )
                    for item in factor_rows
                }
            )
        )
        base = FieldGeneration(
            "",
            parent,
            self.root.sha256,
            digest(tuple(sorted(compiler_hashes))),
            tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
            factor_rows,
            contexts,
            tuple(sorted(provenance, key=lambda item: item.provenance_id)),
            groups,
            tuple(sorted(item["source_id"] for item in descriptors)),
            tuple(sorted(tombstones)),
            tuple(sorted(opaque, key=lambda item: (item.source_id, item.span.byte_start))),
            (),
        )
        return FieldGeneration(
            digest(base.payload()),
            *tuple(
                getattr(base, name)
                for name in (
                    "parent_sha256",
                    "root_sha256",
                    "compiler_sha256",
                    "atoms",
                    "factors",
                    "contexts",
                    "provenance",
                    "source_groups",
                    "active_source_ids",
                    "tombstoned_source_ids",
                    "opaque_evidence",
                    "optional_geometry",
                )
            ),
        )

    def _publish(self, field: FieldGeneration) -> None:
        path = self.root_dir / "generations" / f"{field.generation_sha256}.json"
        if not path.exists():
            _atomic(path, {"revision": "field-generation/2", "field": field})
        _atomic(self.root_dir / "active.json", {"generation_sha256": field.generation_sha256})

    def publish(
        self,
        source: SourceEnvelope,
        *,
        idempotency_key: str,
        compiled: CompiledSource | None = None,
    ) -> MutationReceipt:
        if self.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        transaction = self.root_dir / "transactions" / f"{digest(idempotency_key)}.json"
        if transaction.is_file():
            value = json.loads(transaction.read_text())
            return MutationReceipt(**value)
        if source.kind != "factual" or source.session_id is not None:
            raise ValueError("BEA_PERSISTENT_FACTUAL_SOURCE_REQUIRED")
        if (source.tenant_id, source.reality_id) != (self.root.tenant_id, self.root.reality_id):
            raise ValueError("REALITY_ISOLATION_FAILURE")
        if source.authority != self.root.prior(source.tier):
            raise ValueError("AUTHORITY_POLICY_VIOLATION")
        compiled = compiled or compile_source(source, self.root)
        with self._writer():
            if transaction.is_file():
                return MutationReceipt(**json.loads(transaction.read_text()))
            parent = self.active_generation_sha256
            descriptors = {item["source_id"]: item for item in self._active_descriptors()}
            current = self.load_generation()
            if source.source_id in current.tombstoned_source_ids:
                raise ValueError("SOURCE_TOMBSTONED")
            if source.source_id in descriptors:
                if descriptors[source.source_id]["source_sha256"] == source.source_sha256:
                    return MutationReceipt("committed", idempotency_key, parent, parent, ())
                raise ValueError("SOURCE_IDENTITY_CONFLICT")
            descriptor = {
                **self._descriptor(source),
                **self._compiled_descriptor(source, compiled),
            }
            proposed = (*descriptors.values(), descriptor)
            field = self._materialize(proposed, current.tombstoned_source_ids, parent)
            _atomic(self.root_dir / "sources" / f"{source.source_id}.json", descriptor)
            self._publish(field)
            receipt = MutationReceipt(
                "committed",
                idempotency_key,
                parent,
                field.generation_sha256,
                (source.source_sha256, field.generation_sha256),
            )
            _atomic(transaction, receipt)
            return receipt

    def retract(self, source_id: str, *, idempotency_key: str) -> MutationReceipt:
        transaction = self.root_dir / "transactions" / f"{digest(idempotency_key)}.json"
        if transaction.is_file():
            return MutationReceipt(**json.loads(transaction.read_text()))
        with self._writer():
            parent = self.active_generation_sha256
            current = self.load_generation()
            descriptors = {item["source_id"]: item for item in self._active_descriptors()}
            if source_id not in descriptors:
                raise ValueError("SOURCE_NOT_ACTIVE")
            descriptors.pop(source_id)
            tombstones = tuple(sorted({*current.tombstoned_source_ids, source_id}))
            field = self._materialize(tuple(descriptors.values()), tombstones, parent)
            self._publish(field)
            receipt = MutationReceipt(
                "retracted",
                idempotency_key,
                parent,
                field.generation_sha256,
                (field.generation_sha256,),
            )
            _atomic(transaction, receipt)
            return receipt

    def load_generation(self, generation_sha256: str | None = None) -> FieldGeneration:
        generation = generation_sha256 or self.active_generation_sha256
        if generation is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        path = self.root_dir / "generations" / f"{generation}.json"
        if not path.is_file():
            raise ValueError("GENERATION_NOT_FOUND")
        value = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(value, dict)
            or set(value) != {"revision", "field"}
            or value["revision"] != "field-generation/2"
        ):
            raise ValueError("GENERATION_SCHEMA_MISMATCH")
        field = field_from_dict(value["field"])
        if field.generation_sha256 != generation or digest(field.payload()) != generation:
            raise ValueError("GENERATION_HASH_MISMATCH")
        return field

    def verify(self, generation_sha256: str | None = None) -> dict[str, Any]:
        try:
            field = self.load_generation(generation_sha256)
            failures = []
            if self.root is None or field.root_sha256 != self.root.sha256:
                failures.append("ROOT_HASH_MISMATCH")
            descriptors = []
            for source_id in field.active_source_ids:
                descriptor = json.loads(
                    (self.root_dir / "sources" / f"{source_id}.json").read_text(encoding="utf-8")
                )
                descriptors.append(descriptor)
                envelope = self._envelope(descriptor)
                if digest(envelope.source_bytes) != descriptor["source_sha256"]:
                    failures.append("SOURCE_HASH_MISMATCH")
            rebuilt = self._materialize(
                tuple(descriptors), field.tombstoned_source_ids, field.parent_sha256
            )
            if rebuilt != field:
                failures.append("GENERATION_REPLAY_MISMATCH")
            return {
                "verified": not failures,
                "generation_sha256": field.generation_sha256,
                "atom_count": len(field.atoms),
                "factor_count": len(field.factors),
                "failure_codes": tuple(failures),
            }
        except (OSError, TypeError, ValueError) as exc:
            return {
                "verified": False,
                "generation_sha256": generation_sha256,
                "failure_codes": (str(exc),),
            }

    def store_result(self, result_sha256: str, value: Any) -> None:
        _atomic(self.root_dir / "results" / f"{result_sha256}.json", value)

    def store_language_report(self, source_id: str, value: Any) -> None:
        _atomic(self.root_dir / "language-reports" / f"{source_id}.json", value)

    def language_report(self, source_id: str) -> dict[str, Any]:
        path = self.root_dir / "language-reports" / f"{source_id}.json"
        if not path.is_file():
            raise ValueError("LANGUAGE_COMPILATION_REPORT_NOT_FOUND")
        value = json.loads(path.read_text(encoding="utf-8"))
        expected = value.get("audit_sha256")
        payload = {**value, "audit_sha256": ""}
        if not isinstance(expected, str) or digest(payload) != expected:
            raise ValueError("LANGUAGE_COMPILATION_REPORT_HASH_MISMATCH")
        return value

    def result(self, result_sha256: str) -> dict[str, Any]:
        path = self.root_dir / "results" / f"{result_sha256}.json"
        if not path.is_file():
            raise ValueError("RESULT_NOT_FOUND")
        return json.loads(path.read_text(encoding="utf-8"))
