from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from .contracts import CompilationTransaction, GenerationManifest
from .util import digest, read_json, write_json


class TransactionalField:
    """Append-only G2.21 field generations with an atomic active pointer."""

    def __init__(self, root: Path, *, compiler_revision: str, model_hash: str, code_hash: str) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "active-generation.json"
        self.compiler_revision = compiler_revision
        self.model_hash = model_hash
        self.code_hash = code_hash

    def active(self) -> dict:
        if not self.pointer.exists():
            return {"generation": 0, "transactions": [], "manifest": None}
        pointer = read_json(self.pointer)
        return read_json(self.root / pointer["file"])

    def commit(self, transaction: CompilationTransaction, *, inject_failure: bool = False) -> GenerationManifest:
        active = self.active()
        generation = int(active["generation"]) + 1
        entries = list(active["transactions"]) + [self._record(transaction)]
        substrate = digest([item["semantic_hash"] for item in entries])
        artifact = digest([item["artifact_hash"] for item in entries])
        archive = digest([item["archive_hash"] for item in entries])
        manifest = GenerationManifest(generation, int(active["generation"]) or None, substrate, artifact, archive, self.compiler_revision, self.model_hash, self.code_hash, False)
        payload = {"generation": generation, "transactions": entries, "manifest": asdict(manifest)}
        temporary = self.root / f"generation-{generation}.json.tmp"
        final = self.root / f"generation-{generation}.json"
        write_json(temporary, payload)
        if inject_failure:
            raise OSError("G221_INJECTED_COMMIT_FAILURE")
        os.replace(temporary, final)
        committed = asdict(GenerationManifest(**{**asdict(manifest), "committed": True}))
        payload["manifest"] = committed
        write_json(final, payload)
        pointer_tmp = self.root / "active-generation.tmp"
        write_json(pointer_tmp, {"generation": generation, "file": final.name, "manifest_hash": digest(committed)})
        os.replace(pointer_tmp, self.pointer)
        return GenerationManifest(**committed)

    @staticmethod
    def _record(transaction: CompilationTransaction) -> dict:
        body = transaction.body
        return {
            "source": asdict(transaction.source),
            "body_id": body.body_id,
            "source_text": body.source_span.text,
            "source_hash": body.source_hash,
            "left": repr(body.left),
            "right": repr(body.right),
            "reality_key": body.reality_key,
            "scope_key": body.scope_key,
            "source_class": body.source_class,
            "authority": body.authority,
            "semantic_hash": transaction.semantic_hash,
            "artifact_hash": transaction.artifact_hash,
            "archive_hash": transaction.archive_hash,
        }
