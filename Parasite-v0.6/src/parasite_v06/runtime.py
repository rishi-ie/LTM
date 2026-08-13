"""Persistent Root-driven runtime. SQLite is unnecessary for this bounded slice."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from .compiler import compile_document
from .contracts import Unit, digest
from .optimizer import solve, verify as verify_solver
from .root import profile


def _unit(row: dict[str, Any]) -> Unit:
    return Unit(**{**row, "ports": tuple(tuple(x) for x in row["ports"])})


class ParasiteRuntime:
    def __init__(self, state: str | Path):
        self.path = Path(state)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else None

    def _write(self) -> None:
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, sort_keys=True, separators=(",", ":")))
        temp.replace(self.path)

    def init(self, root_document: dict[str, Any]) -> dict:
        if self.data is not None: raise ValueError("ALREADY_INITIALIZED")
        tenant, reality, _source, units = compile_document(root_document)
        if any(unit.tier != "root" for unit in units): raise ValueError("INIT_ROOT_ONLY")
        root, root_hash = profile(units)
        generation = digest((root_hash, tuple(unit.semantic_hash for unit in units)))
        self.data = {"tenant_id": tenant, "reality_id": reality, "active_generation": generation,
                     "generations": {generation: {"units": [unit.public() for unit in units], "root": root, "root_hash": root_hash}},
                     "persistent": [], "sessions": {}, "queries": {}}
        self._write(); return {"generation": generation, "root_hash": root_hash}

    def _check(self, tenant: str, reality: str) -> None:
        if self.data is None: raise ValueError("NOT_INITIALIZED")
        if (tenant, reality) != (self.data["tenant_id"], self.data["reality_id"]): raise ValueError("REALITY_OR_TENANT_ISOLATION")

    def _root(self) -> tuple[dict, str, list[Unit]]:
        generation = self.data["active_generation"]
        record = self.data["generations"][generation]
        return record["root"], generation, [_unit(unit) for unit in record["units"]]

    def compile(self, document: dict[str, Any]) -> dict:
        tenant, reality, _source, units = compile_document(document); self._check(tenant, reality)
        roots = [unit for unit in units if unit.tier == "root"]
        if roots:
            if len(roots) != len(units): raise ValueError("ROOT_DOCUMENT_MIXED")
            root, root_hash = profile(roots); generation = digest((root_hash, tuple(unit.semantic_hash for unit in roots)))
            self.data["generations"].setdefault(generation, {"units": [unit.public() for unit in roots], "root": root, "root_hash": root_hash})
            self.data["active_generation"] = generation; self._write()
            return {"disposition": "accepted", "generation": generation, "semantic_hash": digest(tuple(unit.semantic_hash for unit in roots))}
        known = {row["unit_id"] for row in self.data["persistent"]}
        for session in self.data["sessions"].values(): known.update(row["unit_id"] for row in session)
        if any(unit.unit_id in known for unit in units): raise ValueError("DUPLICATE_PERSISTENT_UNIT")
        for unit in units:
            if unit.tier == "secondary":
                if not unit.session_id: raise ValueError("SECONDARY_SESSION_REQUIRED")
                session = self.data["sessions"].setdefault(unit.session_id, [])
                if unit.kind == "correction":
                    target = str(unit.payload.get("target", "")); session[:] = [row for row in session if row["unit_id"] != target]
                else: session.append(unit.public())
            else: self.data["persistent"].append(unit.public())
        self._write()
        return {"disposition": "accepted", "semantic_hash": digest(tuple(unit.semantic_hash for unit in units)), "units": len(units)}

    def ask(self, request: dict[str, Any]) -> dict:
        tenant, reality = request.get("tenant_id"), request.get("reality_id"); self._check(tenant, reality)
        target, query_id, session = request.get("target"), request.get("query_id"), request.get("session_id")
        if not isinstance(target, str) or not isinstance(query_id, str): raise ValueError("QUERY_INVALID")
        root, generation, root_units = self._root()
        units = [_unit(row) for row in self.data["persistent"]] + [_unit(row) for row in self.data["sessions"].get(session, [])]
        result = solve(units, target, root)
        if not verify_solver(units, target, root, result): raise RuntimeError("VERIFICATION_FAILED")
        identities = [unit.payload.get("name") for unit in units if unit.tier == "primary" and unit.kind == "identity"]
        labels = {unit.unit_id: {"tier": unit.tier, "source_id": unit.source_id} for unit in units}
        answer = {"query_id": query_id, "generation": generation, "identity": identities[0] if identities else "Parasite v0.6",
                  "target": target, "disposition": result["disposition"], "selected_polarity": result.get("selected"),
                  "reason": result["reason"], "tension": result["tension"], "support": result["support"], "opposition": result["opposition"],
                  "support_detail": {key: labels[key] for key in (*result["support"], *result["opposition"])}, "root_hash": self.data["generations"][generation]["root_hash"],
                  "verified": True, "trace_hash": digest(result)}
        if not root["disclose_tension"]: answer.pop("tension")
        self.data["queries"][query_id] = answer; self._write(); return answer

    def inspect(self) -> dict:
        if self.data is None: raise ValueError("NOT_INITIALIZED")
        root, generation, root_units = self._root()
        persistent = [_unit(row) for row in self.data["persistent"]]
        counts = {tier: len([unit for unit in root_units + persistent if unit.tier == tier]) for tier in ("root", "primary", "secondary", "weight")}
        counts["secondary"] = sum(len(rows) for rows in self.data["sessions"].values())
        identities = [unit.payload.get("name") for unit in persistent if unit.tier == "primary" and unit.kind == "identity"]
        return {"identity": identities[0] if identities else "Parasite v0.6", "tenant_id": self.data["tenant_id"], "reality_id": self.data["reality_id"],
                "active_generation": generation, "tier_counts": counts, "root_profile": root, "generations": sorted(self.data["generations"]),
                "kernel": ["validation", "provenance", "isolation", "atomic_persistence", "verification", "fail_closed"]}

    def explain(self, query_id: str) -> dict:
        if query_id not in self.data["queries"]: raise ValueError("QUERY_UNKNOWN")
        return self.data["queries"][query_id]

    def clear_session(self, session_id: str) -> int:
        rows = self.data["sessions"].pop(session_id, []); self._write(); return len(rows)

    def activate_generation(self, generation: str) -> None:
        if generation not in self.data["generations"]: raise ValueError("GENERATION_UNKNOWN")
        self.data["active_generation"] = generation; self._write()

    def verify(self) -> dict:
        root, generation, units = self._root(); rebuilt, root_hash = profile(units)
        return {"verified": root == rebuilt and root_hash == self.data["generations"][generation]["root_hash"], "generation": generation,
                "root_hash": root_hash, "persistent_hash": digest(self.data["persistent"]), "session_hash": digest(self.data["sessions"])}
