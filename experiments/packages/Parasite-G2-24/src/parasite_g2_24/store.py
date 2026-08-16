from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from ltm_r2.codec import pack_program, unpack_program

from .core import Compilation, Document, digest, materialize


class FieldStore:
    """Append-only atomic document commits; canonical Mumbranes remain authority."""
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "active.json"

    def _active(self) -> dict:
        return json.loads(self.pointer.read_text()) if self.pointer.exists() else {"generation": 0, "documents": []}

    def commit(self, document: Document, compilation: Compilation, *, interrupt: bool = False) -> str:
        if compilation.source_hash != document.source_hash:
            raise ValueError("G224_SOURCE_HASH_MISMATCH")
        _nodes, fieldir, _archive, program = materialize(document, compilation)
        # ponytail: occurrence identity belongs in the transaction because
        # byte-identical documents may still have distinct source provenance.
        transaction = digest((document.source_id, document.document_id, compilation.transaction_hash, program.artifact_sha256))
        final = self.root / "documents" / transaction
        if not final.exists():
            stage = self.root / "staging" / transaction
            stage.mkdir(parents=True, exist_ok=False)
            (stage / "source.bin").write_bytes(document.exact_bytes)
            (stage / "compilation.json").write_text(json.dumps(asdict(compilation), sort_keys=True, ensure_ascii=False))
            (stage / "representation.json").write_text(json.dumps({
                "g1_nodes": len(fieldir.atoms), "g1_relations": len(fieldir.factors),
                "mumbrane_units": len(program.units), "mumbrane_ports": len(program.ports),
            }, sort_keys=True))
            pack_program(stage / "mumbrane", program)
            if unpack_program(stage / "mumbrane").artifact_sha256 != program.artifact_sha256:
                raise ValueError("G224_PACK_RELOAD_MISMATCH")
            if (stage / "source.bin").read_bytes() != document.exact_bytes:
                raise ValueError("G224_SOURCE_RELOAD_MISMATCH")
            if interrupt:
                return transaction
            final.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage, final)
        active = self._active()
        if transaction not in active["documents"]:
            active = {"generation": active["generation"] + 1, "documents": active["documents"] + [transaction]}
            active["generation_hash"] = digest(active)
            temporary = self.pointer.with_suffix(".tmp")
            temporary.write_text(json.dumps(active, sort_keys=True))
            os.replace(temporary, self.pointer)
        return transaction

    def active(self) -> dict:
        return self._active()
