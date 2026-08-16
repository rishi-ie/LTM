"""Append-only, sanitized runtime observations for the local control panel."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .contracts import canonical, digest, plain

REVISION = "parasite-observation/1"


def _directory(workspace: Path, request_id: str) -> Path:
    return workspace / "observations" / digest((REVISION, request_id))


def record(workspace: Path, request_id: str, stage: str, payload: Any) -> str:
    """Write one immutable event; callers deliberately provide allowlisted payloads."""
    directory = _directory(workspace, request_id)
    directory.mkdir(parents=True, exist_ok=True)
    sequence = len(tuple(directory.glob("*.json")))
    event = {
        "revision": REVISION,
        "request_id": request_id,
        "sequence": sequence,
        "stage": stage,
        "payload": plain(payload),
    }
    encoded = canonical(event).encode()
    secret = os.environ.get("MINIMAX_API_KEY", "")
    if secret and secret.encode() in encoded:
        raise ValueError("OBSERVATION_SECRET_DETECTED")
    event_sha256 = digest(event)
    path = directory / f"{sequence:06d}-{event_sha256}.json"
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    return event_sha256


def events(workspace: Path, request_id: str) -> tuple[dict[str, Any], ...]:
    directory = _directory(workspace, request_id)
    if not directory.is_dir():
        return ()
    output = []
    for expected, path in enumerate(sorted(directory.glob("*.json"))):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("OBSERVATION_CORRUPT") from exc
        if (
            value.get("revision") != REVISION
            or value.get("request_id") != request_id
            or value.get("sequence") != expected
            or digest(value) != path.stem.split("-", 1)[1]
        ):
            raise ValueError("OBSERVATION_CORRUPT")
        output.append(value)
    return tuple(output)


def snapshot(workspace: Path, request_id: str) -> dict[str, Any]:
    rows = events(workspace, request_id)
    merged: dict[str, Any] = {}
    for row in rows:
        payload = row["payload"]
        if isinstance(payload, dict):
            merged.update(payload)
    return {
        "revision": REVISION,
        "request_id": request_id,
        "current_stage": rows[-1]["stage"] if rows else None,
        "timeline": tuple(row["stage"] for row in rows),
        "events": rows,
        "snapshot": merged,
    }
