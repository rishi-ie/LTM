from __future__ import annotations

import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path

from ltm_r2.codec import pack_program, unpack_program

from .contracts import SentenceCompilation, SourceDocument, stable_hash
from .index import build_index
from .mumbrane import materialize


class SentenceFieldStore:
    """Atomic one-document generations for the isolated experiment."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = root / "active.json"

    def commit(self, document: SourceDocument, compilation: SentenceCompilation, *, interrupt: bool = False) -> str:
        if document.source_hash != compilation.source_hash or document.text != compilation.exact_text:
            raise ValueError("G223_SOURCE_MISMATCH")
        nodes, fieldir, archive, program = materialize(document, compilation)
        generation_hash = stable_hash((compilation.transaction_hash, program.artifact_sha256, repr(fieldir), repr(archive)))
        final = self.root / "generations" / generation_hash
        if final.exists():
            return generation_hash
        stage = self.root / "staging" / generation_hash
        stage.mkdir(parents=True, exist_ok=False)
        (stage / "source.bin").write_bytes(document.exact_bytes)
        (stage / "compilation.json").write_text(json.dumps(asdict(compilation), sort_keys=True, ensure_ascii=False))
        (stage / "index.json").write_text(json.dumps(build_index(compilation).as_dict(), sort_keys=True))
        (stage / "representation.json").write_text(json.dumps({
            "g1_nodes": len(nodes), "g1_relations": 0,
            "mumbrane_units": len(program.units), "mumbrane_ports": len(program.ports),
            "fieldir_atoms": len(fieldir.atoms), "fieldir_factors": len(fieldir.factors),
        }, sort_keys=True))
        pack_program(stage / "mumbrane", program)
        manifest = {
            "generation_hash": generation_hash,
            "source_hash": document.source_hash,
            "transaction_hash": compilation.transaction_hash,
            "tenant_id": document.tenant_id,
            "reality_id": document.reality_id,
            "scope_key": document.scope_key,
            "sentence_count": len(compilation.sentences),
            "encoder_batches": compilation.encoder_batches,
            "mumbrane_artifact_hash": program.artifact_sha256,
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))
        reloaded = unpack_program(stage / "mumbrane")
        if reloaded.artifact_sha256 != program.artifact_sha256 or (stage / "source.bin").read_bytes() != document.exact_bytes:
            raise ValueError("G223_RELOAD_MISMATCH")
        if interrupt:
            return generation_hash
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage, final)
        pointer_tmp = self.pointer.with_suffix(".tmp")
        pointer_tmp.write_text(json.dumps({"generation_hash": generation_hash, "path": str(final.relative_to(self.root))}, sort_keys=True))
        os.replace(pointer_tmp, self.pointer)
        staging = self.root / "staging"
        if staging.exists() and not any(staging.iterdir()):
            shutil.rmtree(staging)
        return generation_hash

    def read(self) -> dict:
        if not self.pointer.exists():
            return {}
        pointer = json.loads(self.pointer.read_text())
        root = self.root / pointer["path"]
        manifest = json.loads((root / "manifest.json").read_text())
        manifest["source_bytes"] = (root / "source.bin").read_bytes()
        manifest["compilation"] = json.loads((root / "compilation.json").read_text())
        manifest["index"] = json.loads((root / "index.json").read_text())
        return manifest

