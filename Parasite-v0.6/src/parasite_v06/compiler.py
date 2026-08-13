"""Deterministic structured MumbraneDocument compiler; no language inference."""

from __future__ import annotations

from hashlib import sha256
from typing import Any

from .contracts import Unit, canonical, digest

TIERS = {"root", "primary", "secondary", "weight"}
KINDS = {"config", "identity", "behavior", "fact", "rule", "context", "preference", "correction"}


def _source_hash(document: dict[str, Any]) -> str:
    text = document.get("source_text", "")
    if not isinstance(text, str):
        raise ValueError("SOURCE_TEXT_INVALID")
    actual = sha256(text.encode()).hexdigest()
    supplied = document.get("source_hash", actual)
    if supplied != actual:
        raise ValueError("SOURCE_HASH_MISMATCH")
    return actual


def compile_document(document: dict[str, Any]) -> tuple[str, str, str, tuple[Unit, ...]]:
    if not isinstance(document, dict):
        raise ValueError("DOCUMENT_INVALID")
    tenant, reality, source = (document.get(name) for name in ("tenant_id", "reality_id", "source_id"))
    if not all(isinstance(value, str) and value for value in (tenant, reality, source)):
        raise ValueError("DOCUMENT_IDENTITY_REQUIRED")
    source_hash = _source_hash(document)
    raw = document.get("units")
    if not isinstance(raw, list) or not raw:
        raise ValueError("UNITS_REQUIRED")
    output: list[Unit] = []
    ids: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("UNIT_INVALID")
        tier, kind = item.get("tier"), item.get("kind")
        if tier not in TIERS or kind not in KINDS:
            raise ValueError("UNIT_TIER_OR_KIND_INVALID")
        if tier == "root" and kind != "config":
            raise ValueError("ROOT_MUST_BE_CONFIG")
        if tier != "root" and kind == "config":
            raise ValueError("CONFIG_MUST_BE_ROOT")
        payload = item.get("payload", {})
        if not isinstance(payload, dict):
            raise ValueError("UNIT_PAYLOAD_INVALID")
        polarity = int(item.get("polarity", 1))
        authority = float(item.get("authority", 1.0))
        if polarity not in (-1, 1) or not 0 <= authority <= 1:
            raise ValueError("UNIT_SIGN_OR_AUTHORITY_INVALID")
        scope = item.get("scope", "global")
        session_id = item.get("session_id")
        if not isinstance(scope, str) or not scope or (session_id is not None and not isinstance(session_id, str)):
            raise ValueError("UNIT_SCOPE_INVALID")
        ports = item.get("ports", [])
        if not isinstance(ports, list) or any(not isinstance(port, dict) or set(port) != {"role", "target"} or not all(isinstance(port[x], str) and port[x] for x in port) for port in ports):
            raise ValueError("UNIT_PORT_INVALID")
        semantic = {"tier": tier, "kind": kind, "payload": payload, "polarity": polarity, "authority": authority,
                    "scope": scope, "session_id": session_id, "ports": sorted((p["role"], p["target"]) for p in ports)}
        unit_id = str(item.get("id") or digest((tenant, reality, semantic)))
        if unit_id in ids:
            raise ValueError("DUPLICATE_UNIT_ID")
        ids.add(unit_id)
        output.append(Unit(unit_id, tier, kind, payload, polarity, authority, scope, session_id,
                           tuple(sorted((p["role"], p["target"]) for p in ports)), source, source_hash, digest(semantic)))
    return tenant, reality, source_hash, tuple(sorted(output, key=lambda unit: unit.unit_id))


def document_hash(document: dict[str, Any]) -> str:
    _tenant, _reality, _source_hash_value, units = compile_document(document)
    return digest(tuple(unit.semantic_hash for unit in units))
