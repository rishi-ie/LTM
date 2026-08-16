"""Immutable reality generations for the F4 structured-world experiment."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import shutil
from typing import Any

from ltm_r2.codec import digest, unpack_program

from .core import BootstrapProfile, compile_primary, compile_root, compile_units, execute, semantic_document_hash, validate_reality_document


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path.with_suffix(path.suffix + ".tmp")
    candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")))
    candidate.replace(path)


class RealityRuntime:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace)
        self.state_path = self.workspace / "state.json"
        self.data = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"tenant_id": None, "reality_id": None, "active_root": None, "active_primary": None, "active_state": None, "roots": {}, "primaries": {}, "states": {}, "queries": {}}

    def _write(self) -> None:
        _atomic_json(self.state_path, self.data)

    def bootstrap(self, template: dict[str, Any]) -> dict[str, Any]:
        tenant, reality = template.get("tenant_id"), template.get("reality_id")
        if self.data["tenant_id"] is not None and (tenant, reality) != (self.data["tenant_id"], self.data["reality_id"]):
            raise ValueError("REALITY_OR_TENANT_ISOLATION")
        candidate = self.workspace / "roots" / "candidate"
        if candidate.exists():
            shutil.rmtree(candidate)
        profile, program = compile_root(template, candidate)
        destination = self.workspace / "roots" / profile.root_hash
        if not destination.exists():
            candidate.rename(destination)
        elif candidate.exists():
            shutil.rmtree(candidate)
        self.data["tenant_id"], self.data["reality_id"] = tenant, reality
        self.data["roots"].setdefault(profile.root_hash, {"template": template, "program_hash": program.substrate_sha256, "compiler_contract_hash": profile.compiler_contract_hash})
        self.data["active_root"] = profile.root_hash
        primary = self.data["primaries"].get(profile.root_hash)
        self.data["active_primary"] = None if primary is None else primary["generation"]
        matching = [generation for generation, state in self.data["states"].items() if state["root_hash"] == profile.root_hash and state["primary_hash"] == self.data["active_primary"]]
        self.data["active_state"] = sorted(matching)[-1] if matching else None
        self._write()
        return {"root_generation": profile.root_hash, "compiler_contract_hash": profile.compiler_contract_hash}

    def _profile(self) -> BootstrapProfile:
        generation = self.data["active_root"]
        if generation is None:
            raise ValueError("ROOT_NOT_ACTIVE")
        record = self.data["roots"].get(generation)
        if record is None:
            raise ValueError("ROOT_GENERATION_UNKNOWN")
        profile, _program = compile_root(record["template"])
        if profile.root_hash != generation:
            raise ValueError("ROOT_GENERATION_CORRUPT")
        return profile

    def compile_primary(self, source: dict[str, Any]) -> dict[str, Any]:
        profile = self._profile()
        candidate = self.workspace / "primaries" / "candidate"
        if candidate.exists():
            shutil.rmtree(candidate)
        program, meta = compile_primary(profile, source, tenant=self.data["tenant_id"], reality=self.data["reality_id"], destination=candidate)
        destination = self.workspace / "primaries" / meta["primary_generation"]
        if not destination.exists():
            candidate.rename(destination)
        elif candidate.exists():
            shutil.rmtree(candidate)
        self.data["primaries"][profile.root_hash] = {"generation": meta["primary_generation"], "source": source, "program_hash": program.substrate_sha256, "meta": meta}
        self.data["active_primary"] = meta["primary_generation"]
        self._write()
        empty = {"weight_sources": {}, "secondary_sources": {}, "tombstones": [], "revision_log": [], "parent": None}
        self._commit_state(empty)
        return meta

    def _current_snapshot(self) -> dict[str, Any]:
        generation = self.data["active_state"]
        if generation is None:
            raise ValueError("STATE_NOT_ACTIVE")
        state = self.data["states"][generation]
        return {name: deepcopy(state[name]) for name in ("weight_sources", "secondary_sources", "tombstones", "revision_log", "parent")}

    @staticmethod
    def _scope_key(document: dict[str, Any]) -> str:
        return "weight" if document["tier"] == "weight" else str(document["session_id"])

    def apply(self, document: dict[str, Any]) -> dict[str, Any]:
        profile = self._profile()
        if self.data["active_primary"] is None:
            raise ValueError("PRIMARY_NOT_ACTIVE")
        validate_reality_document(profile, document, self.data["tenant_id"], self.data["reality_id"])
        snapshot = self._current_snapshot()
        scope = snapshot["weight_sources"] if document["tier"] == "weight" else snapshot["secondary_sources"].setdefault(str(document["session_id"]), {})
        previous = scope.get(document["source_id"])
        expected_parent = None if previous is None else previous["revision"]
        if document["parent_revision"] != expected_parent:
            raise ValueError("SOURCE_PARENT_REVISION_INVALID")
        active = {} if previous is None or document["mode"] == "replace_source" else deepcopy(previous["active"])
        if document["mode"] == "replace_source" and previous:
            for unit_id in previous["active"]:
                snapshot["tombstones"].append({"tier": document["tier"], "session_id": document["session_id"], "source_id": document["source_id"], "target_unit_id": unit_id, "revision": document["source_revision"], "reason": "replace_source"})
        retractions = [operation for operation in document["operations"] if operation["op"] == "retract"]
        puts = [operation for operation in document["operations"] if operation["op"] == "put"]
        for operation in retractions:
            target = operation["target_unit_id"]
            if target not in active:
                raise ValueError("RETRACTION_TARGET_INVALID")
            del active[target]
            snapshot["tombstones"].append({"tier": document["tier"], "session_id": document["session_id"], "source_id": document["source_id"], "target_unit_id": target, "revision": document["source_revision"], "reason": operation["reason"]})
        for operation in puts:
            unit_id = operation["source_unit_id"]
            if unit_id in active:
                raise ValueError("SILENT_OVERWRITE_REJECTED")
            row = {key: value for key, value in operation.items() if key not in {"operation_id", "op"}}
            if isinstance(row.get("inputs"), list) and profile.tier(document["tier"]).input_order == "unordered":
                row["inputs"] = sorted(row["inputs"])
            active[unit_id] = row
        scope[document["source_id"]] = {"revision": document["source_revision"], "source_text": document["source_text"], "active": active, "document_hash": semantic_document_hash(document)}
        snapshot["revision_log"].append({"tier": document["tier"], "session_id": document["session_id"], "source_id": document["source_id"], "source_revision": document["source_revision"], "parent_revision": document["parent_revision"], "document_hash": semantic_document_hash(document)})
        snapshot["parent"] = self.data["active_state"]
        return self._commit_state(snapshot)

    def clear_session(self, session_id: str, reason: str) -> dict[str, Any]:
        if not session_id or not reason:
            raise ValueError("SESSION_CLEAR_INVALID")
        snapshot = self._current_snapshot()
        sources = snapshot["secondary_sources"].get(session_id, {})
        for source_id, source in sources.items():
            for unit_id in source["active"]:
                snapshot["tombstones"].append({"tier": "secondary", "session_id": session_id, "source_id": source_id, "target_unit_id": unit_id, "revision": f"clear:{digest((session_id, reason, self.data['active_state']))[:16]}", "reason": reason})
        snapshot["secondary_sources"][session_id] = {}
        snapshot["revision_log"].append({"tier": "secondary", "session_id": session_id, "source_id": "*", "source_revision": "clear", "parent_revision": None, "document_hash": digest((session_id, reason))})
        snapshot["parent"] = self.data["active_state"]
        return self._commit_state(snapshot)

    def _commit_state(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        profile = self._profile()
        primary_hash = self.data["active_primary"]
        if primary_hash is None:
            raise ValueError("PRIMARY_NOT_ACTIVE")
        manifest = {"weight_sources": snapshot["weight_sources"], "secondary_sources": snapshot["secondary_sources"]}
        active_manifest_hash = digest(manifest)
        tombstone_hash = digest(snapshot["tombstones"])
        provenance_hash = digest(snapshot["revision_log"])
        generation = digest((profile.root_hash, primary_hash, snapshot["parent"], active_manifest_hash, tombstone_hash, provenance_hash))
        destination = self.workspace / "states" / generation
        if not destination.exists():
            candidate = self.workspace / "states" / "candidate"
            if candidate.exists():
                shutil.rmtree(candidate)
            candidate.mkdir(parents=True)
            programs = []
            try:
                for source_id, source in sorted(snapshot["weight_sources"].items()):
                    path = candidate / "weight" / digest(source_id)
                    program, _meta = compile_units(profile, "weight", source_id, source["source_text"], list(source["active"].values()), destination=path)
                    programs.append({"tier": "weight", "session_id": None, "source_id": source_id, "path": str(path.relative_to(candidate)), "program_hash": program.substrate_sha256})
                for session_id, sources in sorted(snapshot["secondary_sources"].items()):
                    for source_id, source in sorted(sources.items()):
                        path = candidate / "secondary" / digest((session_id, source_id))
                        program, _meta = compile_units(profile, "secondary", source_id, source["source_text"], list(source["active"].values()), session_id=session_id, destination=path)
                        programs.append({"tier": "secondary", "session_id": session_id, "source_id": source_id, "path": str(path.relative_to(candidate)), "program_hash": program.substrate_sha256})
                destination.parent.mkdir(parents=True, exist_ok=True)
                candidate.rename(destination)
            except Exception:
                if candidate.exists():
                    shutil.rmtree(candidate)
                raise
        else:
            programs = self.data["states"][generation]["programs"]
        state = {**snapshot, "generation": generation, "root_hash": profile.root_hash, "primary_hash": primary_hash, "active_manifest_hash": active_manifest_hash, "tombstone_hash": tombstone_hash, "provenance_hash": provenance_hash, "programs": programs}
        self.data["states"][generation] = state
        self.data["active_state"] = generation
        self._write()
        return {"state_generation": generation, "active_manifest_hash": active_manifest_hash, "tombstone_hash": tombstone_hash, "provenance_hash": provenance_hash}

    def _programs(self, session_id: str | None) -> list[tuple[str, Any]]:
        profile = self._profile()
        state = self.data["states"].get(self.data["active_state"])
        if state is None or state["root_hash"] != profile.root_hash or state["primary_hash"] != self.data["active_primary"]:
            raise ValueError("STATE_GENERATION_INCOMPATIBLE")
        primary = self.data["primaries"][profile.root_hash]
        programs = [("primary", unpack_program(self.workspace / "primaries" / primary["generation"]))]
        for record in state["programs"]:
            if record["tier"] == "weight" or record["session_id"] == session_id:
                programs.append((record["tier"], unpack_program(self.workspace / "states" / state["generation"] / record["path"])))
        return programs

    def ask(self, request: dict[str, Any]) -> dict[str, Any]:
        if request.get("tenant_id") != self.data["tenant_id"] or request.get("reality_id") != self.data["reality_id"]:
            raise ValueError("REALITY_OR_TENANT_ISOLATION")
        if not isinstance(request.get("session_id"), str) or not request["session_id"]:
            raise ValueError("QUERY_SESSION_REQUIRED")
        before = self.data["active_state"]
        result = execute(self._profile(), self._programs(request["session_id"]), request)
        if self.data["active_state"] != before:
            raise ValueError("QUERY_MUTATED_STATE")
        result = {**result, "state_generation": before, "active_manifest_hash": self.data["states"][before]["active_manifest_hash"], "tombstone_hash": self.data["states"][before]["tombstone_hash"], "provenance_hash": self.data["states"][before]["provenance_hash"]}
        result["certificate_hash"] = digest({key: value for key, value in result.items() if key != "certificate_hash"})
        self.data["queries"][str(request["query_id"])] = result
        self._write()
        return result

    def explain(self, query_id: str) -> dict[str, Any]:
        if query_id not in self.data["queries"]:
            raise ValueError("QUERY_UNKNOWN")
        result = deepcopy(self.data["queries"][query_id])
        state = self.data["states"][result["state_generation"]]
        result["active_sources"] = {"weight": sorted(state["weight_sources"]), "secondary": {session: sorted(sources) for session, sources in sorted(state["secondary_sources"].items())}}
        result["tombstones"] = state["tombstones"]
        result["revision_log"] = state["revision_log"]
        return result

    def activate_state(self, generation: str) -> None:
        state = self.data["states"].get(generation)
        if state is None:
            raise ValueError("STATE_GENERATION_UNKNOWN")
        if state["root_hash"] not in self.data["roots"]:
            raise ValueError("STATE_ROOT_UNKNOWN")
        primary = self.data["primaries"].get(state["root_hash"])
        if primary is None or primary["generation"] != state["primary_hash"]:
            raise ValueError("STATE_PRIMARY_UNKNOWN")
        self.data["active_root"], self.data["active_primary"], self.data["active_state"] = state["root_hash"], state["primary_hash"], generation
        if not self.verify()["verified"]:
            raise ValueError("STATE_GENERATION_CORRUPT")
        self._write()

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        profile = self._profile()
        state = None if self.data["active_state"] is None else self.data["states"][self.data["active_state"]]
        programs = [] if state is None else [record for record in state["programs"] if record["tier"] == "weight" or session_id is None or record["session_id"] == session_id]
        return {"active_root": profile.root_hash, "active_primary": self.data["active_primary"], "active_state": self.data["active_state"], "compiler_contract_hash": profile.compiler_contract_hash, "optimizer": profile.optimizer, "tier_contracts": tuple((name, {"scope": contract.scope, "operator": contract.operator, "input_role": contract.input_role, "output_role": contract.output_role, "coordinates": contract.coordinates}) for name, contract in profile.tiers), "programs": programs, "weight_sources": [] if state is None else sorted(state["weight_sources"]), "secondary_sources": {} if state is None else {session: sorted(sources) for session, sources in sorted(state["secondary_sources"].items())}, "tombstones": [] if state is None else state["tombstones"], "revision_log": [] if state is None else state["revision_log"], "historical_states": sorted(self.data["states"])}

    def verify(self) -> dict[str, Any]:
        try:
            profile = self._profile()
            root = self.data["roots"][profile.root_hash]
            ok = unpack_program(self.workspace / "roots" / profile.root_hash).substrate_sha256 == root["program_hash"]
            primary = self.data["primaries"].get(profile.root_hash)
            if primary is not None:
                ok = ok and unpack_program(self.workspace / "primaries" / primary["generation"]).substrate_sha256 == primary["program_hash"]
            state = self.data["states"].get(self.data["active_state"])
            if state is not None:
                ok = ok and state["active_manifest_hash"] == digest({"weight_sources": state["weight_sources"], "secondary_sources": state["secondary_sources"]}) and state["tombstone_hash"] == digest(state["tombstones"]) and state["provenance_hash"] == digest(state["revision_log"])
                for record in state["programs"]:
                    ok = ok and unpack_program(self.workspace / "states" / state["generation"] / record["path"]).substrate_sha256 == record["program_hash"]
            return {"verified": bool(ok), "active_root": profile.root_hash, "active_primary": self.data["active_primary"], "active_state": self.data["active_state"], "state_hash": digest(self.data)}
        except Exception as exc:
            return {"verified": False, "failure": f"{type(exc).__name__}:{exc}", "active_root": self.data.get("active_root"), "active_primary": self.data.get("active_primary"), "active_state": self.data.get("active_state")}
