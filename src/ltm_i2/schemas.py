"""Public/gold-separated JSONL contract for LTM-I2."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA = "ltm-i2-conversation/1"
REQUIRED_GOLD = {"disposition", "activation_eligible", "topology_fingerprint", "persistence_fingerprint", "utility"}


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    case_id: str
    source_id: str
    session_id: str | None
    turn_id: str | None
    tier: str
    text: str
    provenance: str
    gold: dict[str, Any]

    @property
    def public(self) -> dict[str, Any]:
        """The only view allowed to the runtime; it deliberately excludes gold."""
        return {"case_id": self.case_id, "source_id": self.source_id, "session_id": self.session_id,
                "turn_id": self.turn_id, "tier": self.tier, "text": self.text,
                "provenance": self.provenance}

    @classmethod
    def parse(cls, row: dict[str, Any]) -> ConversationTurn:
        if row.get("schema") != SCHEMA:
            raise ValueError("I2_SCHEMA_REVISION_INVALID")
        public = row.get("public")
        gold = row.get("gold")
        if not isinstance(public, dict) or not isinstance(gold, dict):
            raise TypeError("I2_PUBLIC_OR_GOLD_MISSING")
        missing = {"case_id", "source_id", "tier", "text", "provenance"} - public.keys()
        if missing or REQUIRED_GOLD - gold.keys():
            raise ValueError("I2_CONVERSATION_CONTRACT_INCOMPLETE")
        if public["tier"] not in {"request", "weight", "secondary"} or not isinstance(public["text"], str):
            raise ValueError("I2_PUBLIC_TURN_INVALID")
        if public["tier"] == "request" and not public.get("turn_id"):
            raise ValueError("I2_REQUEST_TURN_ID_MISSING")
        return cls(str(public["case_id"]), str(public["source_id"]), public.get("session_id"),
                   public.get("turn_id"), public["tier"], public["text"], str(public["provenance"]), gold)


def load_jsonl(path: str | Path) -> tuple[ConversationTurn, ...]:
    rows = tuple(ConversationTurn.parse(json.loads(line)) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip())
    if len({row.case_id for row in rows}) != len(rows) or len({row.source_id for row in rows}) != len(rows):
        raise ValueError("I2_CASE_OR_SOURCE_ID_NOT_UNIQUE")
    return rows
