"""Content-addressed atomic field store used only by the standalone experiment."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .contracts import SBQFieldArtifacts, SemanticVectorField, SourceEnvelope, canonical, plain


def _atomic_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("wb") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _atomic_json(path: Path, value: Any) -> None:
    _atomic_bytes(path, canonical(value).encode("utf-8"))


class SVFStore:
    def __init__(self, workspace: str | Path):
        self.root = Path(workspace).resolve() / "svf"

    @property
    def active_hash(self) -> str | None:
        path = self.root / "active.json"
        return None if not path.is_file() else json.loads(path.read_text())["field_sha256"]

    def publish(
        self,
        field: SemanticVectorField,
        token_blob: bytes,
        sentence_blob: bytes,
        report: dict[str, object],
        sources: tuple[SourceEnvelope, ...],
        *,
        fail_after: str | None = None,
    ) -> None:
        for source in sources:
            path = self.root / "sources" / f"{source.source_sha256}.bin"
            if not path.exists():
                _atomic_bytes(path, source.source_bytes)
        if fail_after == "sources":
            raise OSError("INJECTED_PUBLICATION_FAILURE")
        generation = self.root / "generations" / field.generation_sha256
        _atomic_bytes(generation / "token-vectors.f32", token_blob)
        if fail_after == "tokens":
            raise OSError("INJECTED_PUBLICATION_FAILURE")
        _atomic_bytes(generation / "sentence-vectors.f32", sentence_blob)
        if fail_after == "sentences":
            raise OSError("INJECTED_PUBLICATION_FAILURE")
        anchors = [*(plain(item) for item in field.tokens), *(plain(item) for item in field.sentences)]
        _atomic_bytes(
            generation / "anchors.ndjson",
            ("\n".join(canonical(item) for item in anchors) + "\n").encode(),
        )
        _atomic_json(generation / "compilation-report.json", report)
        _atomic_json(generation / "manifest.json", field)
        if fail_after == "manifest":
            raise OSError("INJECTED_PUBLICATION_FAILURE")
        _atomic_json(self.root / "active.json", {"field_sha256": field.generation_sha256})

    def publish_sbq(
        self,
        artifacts: SBQFieldArtifacts,
        report: dict[str, object],
        sources: tuple[SourceEnvelope, ...],
    ) -> None:
        self.publish(
            artifacts.field, artifacts.token_vectors, artifacts.sentence_vectors, report, sources
        )
        generation = self.root / "generations" / artifacts.field.generation_sha256
        _atomic_bytes(generation / "token-relations.f32", artifacts.token_relations)
        _atomic_bytes(generation / "attention-cache.f32", artifacts.attention_cache)
        _atomic_json(generation / "geometry.json", artifacts.geometry)
        _atomic_json(generation / "sbq-artifacts.json", {
            "schema": "sbq-field-artifacts/1", "artifacts_sha256": artifacts.sha256,
        })
