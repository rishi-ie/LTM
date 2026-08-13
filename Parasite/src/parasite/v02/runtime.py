"""Canonical, dependency-free Root-driven four-tier runtime for Parasite 0.2.

This module intentionally has no dependency on the historical F-series
packages.  It is the product boundary that carries their qualified contracts
forward: Root configuration is closed, Primary/Weight are reality-scoped,
Secondary is session-scoped, and tools/plans are explicit profile-gated
capabilities.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any


REVISION = "parasite-local/0.2"
CAPABILITY_PROFILES = {
    "local-conversation": {"conversation": True, "tools": False, "planning": False},
    "local-agent": {"conversation": True, "tools": True, "planning": True},
}
ROOT_REQUIRED = {"root_template_revision", "tenant_id", "reality_id", "tier_contracts", "optimizer"}


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path.with_suffix(path.suffix + ".tmp")
    candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    candidate.replace(path)


class LocalParasiteRuntime:
    """Persistent four-tier product state with explicit capability profiles."""

    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace)
        self.path = self.workspace / "parasite-v02.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {
            "revision": REVISION, "profile": "local-conversation", "root": None,
            "primary": None, "weight": {}, "secondary": {}, "events": [], "generations": {},
            "active_generation": None, "pending": {}, "queries": {},
        }

    def _publish(self, reason: str) -> str:
        material = {key: self.data[key] for key in ("revision", "profile", "root", "primary", "weight", "secondary", "events")}
        generation = _hash(("parasite-generation/0.2", self.data["active_generation"], material, reason))
        self.data["generations"][generation] = {"reason": reason, "state_hash": _hash(material)}
        self.data["active_generation"] = generation
        _atomic(self.path, self.data)
        return generation

    @staticmethod
    def _validate_root(root: dict[str, Any]) -> None:
        if root.get("root_template_revision") not in {"root-bootstrap/2", "parasite-root/0.2"}:
            raise ValueError("ROOT_REVISION_UNSUPPORTED")
        if not ROOT_REQUIRED <= set(root):
            raise ValueError("ROOT_REQUIRED_DECLARATION_MISSING")
        tiers = root["tier_contracts"]
        if set(tiers) != {"primary", "weight", "secondary"}:
            raise ValueError("ROOT_TIER_CONTRACT_INVALID")
        for tier, scope in (("primary", "reality"), ("weight", "reality"), ("secondary", "session")):
            if tiers[tier].get("scope") != scope:
                raise ValueError("ROOT_SCOPE_BOUNDARY_INVALID")
        forbidden = {"execute_code", "disable_verification", "disable_isolation", "disable_confirmation"}
        if forbidden & set(root):
            raise ValueError("ROOT_KERNEL_AUTHORITY_VIOLATION")

    def init(self, root: dict[str, Any], primary: dict[str, Any], *, profile: str = "local-conversation") -> dict[str, Any]:
        if self.data["root"] is not None:
            raise ValueError("ALREADY_INITIALIZED")
        if profile not in CAPABILITY_PROFILES:
            raise ValueError("PROFILE_UNKNOWN")
        self._validate_root(root)
        if primary.get("tenant_id") != root["tenant_id"] or primary.get("reality_id") != root["reality_id"]:
            raise ValueError("PRIMARY_REALITY_ISOLATION")
        self.data.update(profile=profile, root=deepcopy(root), primary=deepcopy(primary))
        generation = self._publish("init")
        return {"revision": REVISION, "profile": profile, "root_generation": _hash(root), "primary_generation": _hash(primary), "state_generation": generation}

    def _context(self, tenant: str, reality: str, session: str) -> None:
        root = self.data.get("root")
        if root is None:
            raise ValueError("ROOT_NOT_ACTIVE")
        if (tenant, reality) != (root["tenant_id"], root["reality_id"]) or not session:
            raise ValueError("REALITY_OR_SESSION_ISOLATION")

    def apply(self, document: dict[str, Any]) -> dict[str, Any]:
        tier = document.get("tier")
        self._context(document.get("tenant_id"), document.get("reality_id"), document.get("session_id") or "weight")
        if tier not in {"weight", "secondary"}:
            raise ValueError("DOCUMENT_TIER_INVALID")
        if tier == "weight" and document.get("session_id") is not None:
            raise ValueError("WEIGHT_SESSION_SCOPE_INVALID")
        if tier == "secondary" and not document.get("session_id"):
            raise ValueError("SECONDARY_SESSION_SCOPE_INVALID")
        bucket = self.data["weight"] if tier == "weight" else self.data["secondary"].setdefault(document["session_id"], {})
        source = str(document.get("source_id"))
        if not source or source in bucket:
            raise ValueError("SOURCE_ID_INVALID_OR_EXISTS")
        units = document.get("operations", [])
        if not isinstance(units, list) or not units:
            raise ValueError("DOCUMENT_OPERATIONS_INVALID")
        bucket[source] = deepcopy(document)
        generation = self._publish("apply:" + tier)
        return {"disposition": "committed", "tier": tier, "state_generation": generation, "document_hash": _hash(document)}

    def controlled_turn(self, turn: dict[str, Any]) -> dict[str, Any]:
        """Minimal exact command bridge retained as a safe product fallback."""
        self._context(turn.get("tenant_id"), turn.get("reality_id"), turn.get("session_id"))
        text = str(turn.get("text", ""))
        turn_id = str(turn.get("turn_id", ""))
        if not turn_id:
            raise ValueError("TURN_ID_REQUIRED")
        if turn_id in self.data["queries"]:
            return deepcopy(self.data["queries"][turn_id])
        if text == "Clear this session.":
            self.data["secondary"][turn["session_id"]] = {}
            result = {"disposition": "committed", "tier": "secondary", "state_generation": self._publish("clear-session")}
        elif text == "Who are you?":
            identity = next((row.get("name") for row in self.data["primary"].get("units", []) if row.get("kind") == "identity"), "Parasite")
            result = {"disposition": "identity", "response_text": f"I am {identity}, a verified bounded local Parasite instance.", "state_generation": self.data["active_generation"]}
        elif text.startswith('Is "') and text.endswith('" supported?'):
            claim = text[4:-12]
            result = self._query_claim(turn, claim)
        else:
            result = {"disposition": "clarification_required", "response_text": "Use a registered controlled command; no active state was changed.", "state_generation": self.data["active_generation"]}
        self.data["queries"][turn_id] = deepcopy(result)
        _atomic(self.path, self.data)
        return result

    def _query_claim(self, turn: dict[str, Any], claim: str) -> dict[str, Any]:
        support: list[dict[str, Any]] = []
        for source in self.data["weight"].values():
            support.extend(source.get("operations", []))
        for source in self.data["secondary"].get(turn["session_id"], {}).values():
            support.extend(source.get("operations", []))
        positive = sum(float(row.get("authority", 1.0)) for row in support if row.get("atom") == claim and row.get("polarity") == "positive")
        negative = sum(float(row.get("authority", 1.0)) for row in support if row.get("atom") == claim and row.get("polarity") == "negative")
        if positive == negative:
            disposition, text = "abstain", f'The current state does not establish "{claim}".'
        elif positive > negative:
            disposition, text = "candidate", f'In reality "{turn["reality_id"]}", "{claim}" is positively supported.'
        else:
            disposition, text = "candidate", f'In reality "{turn["reality_id"]}", "{claim}" is negatively supported.'
        return {"disposition": disposition, "response_text": text, "claim": claim, "support": positive, "opposition": negative, "tension": min(positive, negative), "state_generation": self.data["active_generation"]}

    def require_capability(self, capability: str) -> None:
        if not CAPABILITY_PROFILES[self.data["profile"]].get(capability, False):
            raise ValueError("PROFILE_" + capability.upper() + "_DISABLED")

    def preview_action(self, request: dict[str, Any]) -> dict[str, Any]:
        self.require_capability("tools")
        self._context(request.get("tenant_id"), request.get("reality_id"), request.get("session_id"))
        token = _hash(("parasite-action-preview/0.2", request, self.data["active_generation"]))
        self.data["pending"][token] = {"kind": "action", "request": deepcopy(request), "state": self.data["active_generation"], "status": "pending"}
        _atomic(self.path, self.data)
        return {"disposition": "preview", "confirmation_token": token, "mutation_performed": False, "profile": self.data["profile"]}

    def preview_plan(self, request: dict[str, Any]) -> dict[str, Any]:
        self.require_capability("planning")
        self._context(request.get("tenant_id"), request.get("reality_id"), request.get("session_id"))
        token = _hash(("parasite-plan-preview/0.2", request, self.data["active_generation"]))
        self.data["pending"][token] = {"kind": "plan", "request": deepcopy(request), "state": self.data["active_generation"], "status": "pending"}
        _atomic(self.path, self.data)
        return {"disposition": "preview", "confirmation_token": token, "mutation_performed": False, "profile": self.data["profile"]}

    def inspect(self, session: str | None = None) -> dict[str, Any]:
        return {"revision": REVISION, "profile": self.data["profile"], "capabilities": CAPABILITY_PROFILES[self.data["profile"]], "root_generation": None if self.data["root"] is None else _hash(self.data["root"]), "primary_generation": None if self.data["primary"] is None else _hash(self.data["primary"]), "state_generation": self.data["active_generation"], "weight_sources": len(self.data["weight"]), "secondary_sources": len(self.data["secondary"].get(session, {})) if session else sum(len(value) for value in self.data["secondary"].values()), "pending": sum(1 for row in self.data["pending"].values() if row["status"] == "pending"), "verified": self.verify()["verified"]}

    def verify(self) -> dict[str, Any]:
        valid = self.data.get("revision") == REVISION and self.data.get("root") is not None
        if valid:
            try:
                self._validate_root(self.data["root"])
            except ValueError:
                valid = False
        return {"verified": valid, "revision": REVISION, "state_generation": self.data["active_generation"], "state_hash": _hash(self.data)}
