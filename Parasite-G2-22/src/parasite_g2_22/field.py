from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path

from .contracts import (
    DocumentCompilation,
    DocumentTransaction,
    ParagraphCompilation,
    ParagraphRequest,
    SourceEnvelope,
    stable_hash,
)
from .g1writer import materialize, materialize_document
from .index import build_index, index_from_dict, merge_indexes


class MumbraneField:
    """Experiment-only append-only field with pointer-swapped generations."""

    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "generation.json"

    def _read(self) -> dict:
        if not self.pointer.exists():
            return {"generation": 0, "transactions": []}
        pointer = json.loads(self.pointer.read_text())
        return json.loads((self.root / pointer["file"]).read_text()) if "file" in pointer else pointer

    def commit(self, request: ParagraphRequest, compilation: ParagraphCompilation) -> str:
        if compilation.disposition != "accept":
            raise ValueError("G222_NON_ACCEPTED_COMMIT")
        mumbrane, fieldir, archive = materialize(request, compilation)
        current = self._read()
        generation = int(current["generation"]) + 1
        record = {"request": asdict(request), "compilation": asdict(compilation),
                  "mumbrane_substrate_sha256": mumbrane.substrate_sha256,
                  "fieldir": repr(fieldir), "archive": repr(archive)}
        final = self.root / f"generation-{generation}.json"
        temporary = final.with_suffix(".tmp")
        temporary.write_text(json.dumps({"generation": generation, "transactions": current["transactions"] + [record]}, sort_keys=True, ensure_ascii=False))
        os.replace(temporary, final)
        pointer_tmp = self.pointer.with_suffix(".tmp")
        pointer_tmp.write_text(json.dumps({"generation": generation, "file": final.name}, sort_keys=True))
        os.replace(pointer_tmp, self.pointer)
        return compilation.transaction_hash

    def read(self) -> dict:
        return self._read()

    def commit_document(self, envelope: SourceEnvelope, compilation: DocumentCompilation) -> str:
        """Stage all windows and activate exactly one complete document generation."""
        if compilation.disposition != "accept" or not compilation.transaction_hash:
            raise ValueError("G222_NON_ACCEPTED_DOCUMENT_COMMIT")
        mumbrane, fieldir, archive = materialize_document(envelope, compilation)
        current = self._read()
        generation = int(current["generation"]) + 1
        base_hash = stable_hash(current)
        transaction = DocumentTransaction(
            compilation.transaction_hash, envelope.tenant_id, envelope.reality_id,
            envelope.source_id, envelope.source_sha256, base_hash,
            compilation.transaction_hash, tuple(row.semantic_hash for row in compilation.windows),
        )
        final_root = self.root / f"generation-{generation}"
        if final_root.exists():
            completed_path = final_root / "generation.json"
            if not completed_path.exists():
                raise ValueError("G222_DOCUMENT_GENERATION_COLLISION")
            completed = json.loads(completed_path.read_text())
            latest = completed.get("transactions", ())[-1] if completed.get("transactions") else {}
            if latest.get("transaction", {}).get("transaction_id") != transaction.transaction_id:
                raise ValueError("G222_DOCUMENT_GENERATION_COLLISION")
            pointer_tmp = self.pointer.with_suffix(".tmp")
            pointer_tmp.write_text(json.dumps({"generation": generation, "file": f"{final_root.name}/generation.json"}, sort_keys=True))
            os.replace(pointer_tmp, self.pointer)
            return str(completed["generation_hash"])
        stage = self.root / "staging" / transaction.transaction_id
        stage.mkdir(parents=True, exist_ok=True)
        source_path = stage / "source.txt"
        if source_path.exists() and source_path.read_bytes() != envelope.exact_bytes:
            raise ValueError("G222_STAGED_SOURCE_MISMATCH")
        if not source_path.exists():
            source_path.write_bytes(envelope.exact_bytes)
        window_root = stage / "windows"
        window_root.mkdir(exist_ok=True)
        for window in compilation.windows:
            path = window_root / f"{window.window_id}.json"
            value = json.dumps(asdict(window), sort_keys=True, ensure_ascii=False)
            if path.exists() and path.read_text() != value:
                raise ValueError("G222_STAGED_WINDOW_MISMATCH")
            if not path.exists():
                path.write_text(value)
        generation_hash = stable_hash([
            base_hash, compilation.transaction_hash, mumbrane.substrate_sha256,
            repr(fieldir), repr(archive), transaction.window_hashes,
        ])
        document_index = build_index(envelope, compilation, generation_hash)
        previous_index = None
        if current.get("transactions") and current["transactions"][-1].get("index"):
            previous_index = index_from_dict(current["transactions"][-1]["index"])
        derived = merge_indexes(tuple(row for row in (previous_index, document_index) if row is not None), generation_hash)
        record = {
            "source_id": envelope.source_id,
            "source_hash": envelope.source_sha256,
            "tenant_id": envelope.tenant_id,
            "reality_id": envelope.reality_id,
            "scope_key": envelope.scope_key,
            "transaction": asdict(transaction),
            "compilation": asdict(compilation),
            "mumbrane_substrate_sha256": mumbrane.substrate_sha256,
            "fieldir": repr(fieldir),
            "archive": repr(archive),
            "document_index": document_index.as_dict(),
            "index": derived.as_dict(),
        }
        payload = {"generation": generation, "generation_hash": generation_hash, "transactions": current["transactions"] + [record]}
        (stage / "generation.json").write_text(json.dumps(payload, sort_keys=True, ensure_ascii=False))
        # Reload before the pointer can change.
        reloaded = json.loads((stage / "generation.json").read_text())
        if reloaded["generation_hash"] != generation_hash or source_path.read_bytes() != envelope.exact_bytes:
            raise ValueError("G222_DOCUMENT_RELOAD_FAILED")
        final_root.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage, final_root)
        staging_root = self.root / "staging"
        if staging_root.exists() and not any(staging_root.iterdir()):
            shutil.rmtree(staging_root)
        pointer_tmp = self.pointer.with_suffix(".tmp")
        pointer_tmp.write_text(json.dumps({"generation": generation, "file": f"{final_root.name}/generation.json"}, sort_keys=True))
        os.replace(pointer_tmp, self.pointer)
        return generation_hash

    def read_index(self) -> dict | None:
        current = self._read()
        if not current.get("transactions"):
            return None
        return current["transactions"][-1].get("index")
