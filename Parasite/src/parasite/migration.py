"""Atomic import of explicitly exported Parasite v0.1 state."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from parasite.v02.runtime import LocalParasiteRuntime


def import_v01(artifact_path: str, workspace: str, root: dict, primary: dict, *, profile: str = "local-conversation") -> dict:
    artifact = json.loads(Path(artifact_path).read_text(encoding="utf-8"))
    body = {key: value for key, value in artifact.items() if key != "export_hash"}
    expected = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if artifact.get("migration_revision") != "parasite-v01-export/1" or artifact.get("export_hash") != expected:
        raise ValueError("V01_EXPORT_INVALID")
    runtime = LocalParasiteRuntime(workspace)
    if runtime.data["root"] is not None:
        raise ValueError("V02_IMPORT_TARGET_NOT_EMPTY")
    # v0.1 archive/schema rows are retained verbatim as quarantined provenance:
    # there is no silent semantic re-interpretation into Weight Mumbranes.
    runtime.init(root, primary, profile=profile)
    runtime.data["legacy_import"] = {"artifact_hash": artifact["export_hash"], "catalog": artifact["catalog"], "status": "quarantined_uninterpreted"}
    generation = runtime._publish("explicit-v01-import")
    return {"imported": True, "state_generation": generation, "legacy_status": "quarantined_uninterpreted", "artifact_hash": artifact["export_hash"]}
