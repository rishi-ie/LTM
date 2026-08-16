"""Recompile archived 0.2 source through the v0.3 authority boundary."""

from __future__ import annotations

import json
from pathlib import Path


def _document(runtime, document: dict, *, tier: str, session_id: str | None):
    source_id = str(document.get("source_id"))
    text = str(document.get("source_text") or json.dumps(document, sort_keys=True, separators=(",", ":")))
    result = runtime.ingest(text=text, source_id=source_id, tier=tier, session_id=session_id)
    if not result.get("activation_eligible"):
        raise ValueError(f"MIGRATION_COMPILATION_REJECTED:{source_id}:{result.get('disposition')}")
    if tier == "weight":
        runtime.confirm(result["confirmation_token"])


def import_v02(runtime, state_path: str | Path, *, root, primary) -> dict:
    state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    runtime.init(root, primary)
    count = 0
    for document in state.get("weight", {}).values():
        _document(runtime, document, tier="weight", session_id=None)
        count += 1
    for session_id, documents in state.get("secondary", {}).items():
        for document in documents.values():
            _document(runtime, document, tier="secondary", session_id=session_id)
            count += 1
    return {"disposition": "imported", "sources": count,
            "source_revision": state.get("revision"), "target_revision": "parasite-local/0.3"}
