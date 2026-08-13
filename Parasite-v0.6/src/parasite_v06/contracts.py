"""Small immutable records used by the v0.6 kernel."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import Any


def canonical(value: Any) -> str:
    def normalize(item: Any) -> Any:
        if hasattr(item, "__dataclass_fields__"):
            return normalize(asdict(item))
        if isinstance(item, dict):
            return {str(key): normalize(value) for key, value in sorted(item.items(), key=lambda row: repr(row[0]))}
        if isinstance(item, (tuple, list, set)):
            return [normalize(value) for value in item]
        return item
    return json.dumps(normalize(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Unit:
    unit_id: str
    tier: str
    kind: str
    payload: dict[str, Any]
    polarity: int
    authority: float
    scope: str
    session_id: str | None
    ports: tuple[tuple[str, str], ...]
    source_id: str
    source_hash: str
    semantic_hash: str

    def public(self) -> dict[str, Any]:
        return asdict(self)
