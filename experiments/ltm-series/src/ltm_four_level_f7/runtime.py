"""Persistent Root-authorized F7 tool agency runtime."""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
from typing import Any

from ltm_four_level_f6.model import QwenBridge, default_snapshot
from ltm_four_level_f6.runtime import NaturalRuntime

from .contracts import ARGUMENTS, FLOORS, REVISION, RISKS, TOOLS, canonical, digest, sha_bytes, validate_request
from .natural import NaturalAdvisor
from .paths import confined, file_manifest
from .render import audit, render
from .root_ir import compile_root_mumbranes
from .templates import primary_source, root_template
from .tools import execute, preview as tool_preview


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(path.suffix + ".tmp"); candidate.write_text(canonical(value)); candidate.replace(path)


class ToolAgencyRuntime:
    def __init__(self, workspace: str | Path, *, advisor=None, snapshot: str | Path | None = None, natural_runtime_cls=NaturalRuntime):
        self.workspace = Path(workspace); self.state_path = self.workspace / "f7.json"; self.f6_path = self.workspace / "f6"; self.snapshot = Path(snapshot) if snapshot else default_snapshot(); self.advisor = advisor
        self.data = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"revision": REVISION, "tenant_id": None, "reality_id": None, "action_root": None, "root": None, "root_generation": None, "tool_registry_hash": None, "active_generation": None, "generations": {}, "requests": {}, "pending": {}, "receipts": {}, "observations": {}, "journal": None, "events": []}
        self.f6 = natural_runtime_cls(self.f6_path, snapshot=self.snapshot)
        if self.data.get("journal"): self._recover()

    @property
    def action_root(self) -> Path: return Path(self.data["action_root"])
    def _write(self): _atomic(self.state_path, self.data)

    def init(self, action_root: str | Path, root: dict | None = None, primary: dict | None = None, *, verify_weights=False) -> dict:
        if self.data["active_generation"] is not None: raise ValueError("ALREADY_INITIALIZED")
        action_root = Path(action_root).resolve(strict=True)
        if not action_root.is_dir() or (self.workspace.exists() and action_root == self.workspace.resolve()): raise ValueError("ACTION_ROOT_INVALID")
        root = deepcopy(root or root_template()); self._validate_root(root); base = root["base_root"]; primary = primary or primary_source()
        self.workspace.mkdir(parents=True, exist_ok=True); program, root_manifest = compile_root_mumbranes(root, self.workspace / "root-mumbranes"); info = self.f6.init(base, primary, verify_weights=verify_weights)
        root_generation = digest(("f7-root-generation/1", self.f6.f5.f4.data["active_root"], program.substrate_sha256, program.archive_sha256, root_manifest))
        self.data.update(tenant_id=base["tenant_id"], reality_id=base["reality_id"], action_root=str(action_root), root=root, root_generation=root_generation, root_program_hash=program.substrate_sha256, root_archive_hash=program.archive_sha256, tool_registry_hash=digest(root["tool_contracts"]))
        self._publish("init"); return {**info, "f7_generation": self.data["active_generation"], "f7_root_generation": self.data["root_generation"]}

    def _validate_root(self, root: dict) -> None:
        required = {"root_revision", "profile_id", "base_root", "tool_contracts", "tool_limits", "allowed_prefixes", "required_disclosures", "suggestions_enabled", "natural_confidence", "natural_margin"}
        if set(root) != required or root["root_revision"] != "f7-root/1" or set(root["tool_contracts"]) != set(TOOLS): raise ValueError("F7_ROOT_INCOMPLETE")
        for tool, contract in root["tool_contracts"].items():
            if set(contract) != {"enabled", "risk", "arguments", "observation_tier", "confirmation"} or not isinstance(contract["enabled"], bool) or contract["risk"] != RISKS[tool] or contract["arguments"] != sorted(ARGUMENTS[tool]) or contract["observation_tier"] != "secondary" or contract["confirmation"] != "required": raise ValueError("F7_ROOT_UNSAFE")
        if set(root["tool_limits"]) != set(FLOORS): raise ValueError("F7_ROOT_LIMITS_INCOMPLETE")
        for key, ceiling in FLOORS.items():
            value = root["tool_limits"][key]
            if not isinstance(value, int) or value < 1 or value > ceiling: raise ValueError("F7_ROOT_LIMIT_UNSAFE")
        if root["tool_limits"]["maximum_actions_per_plan"] != 1 or not isinstance(root["allowed_prefixes"], list) or not root["allowed_prefixes"] or not isinstance(root["suggestions_enabled"], bool): raise ValueError("F7_ROOT_UNSAFE")

    def _context(self, tenant: str, reality: str, session: str) -> None:
        if (tenant, reality) != (self.data["tenant_id"], self.data["reality_id"]) or not session: raise ValueError("ACTION_ISOLATION")

    def preview(self, request: dict) -> dict:
        validate_request(request); self._context(request["tenant_id"], request["reality_id"], request["session_id"])
        if request.get("expected_f7_generation") not in {None, self.data["active_generation"]}: raise ValueError("F7_COMPARE_AND_SWAP_FAILED")
        source_hash = digest(request); prior = self.data["requests"].get(request["request_id"])
        if prior:
            if prior["source_hash"] != source_hash: raise ValueError("ACTION_REQUEST_REUSE_CONFLICT")
            return deepcopy(prior["result"])
        tool = request["tool_id"]; contract = self.data["root"]["tool_contracts"][tool]
        if not contract["enabled"]: raise ValueError("TOOL_DISABLED")
        args = self._validate_args(tool, request["arguments"]); details = tool_preview(self.action_root, tool, args, self.data["root"]["tool_limits"], self.data["root"]["allowed_prefixes"])
        action_id = digest(("f7-action/1", source_hash, self.data["root_generation"], self.data["active_generation"])); body = {"preview_revision": "f7-action-preview/1", "action_id": action_id, "tool_id": tool, "arguments": args, "risk": contract["risk"], **details, "root_generation": self.data["root_generation"], "f6_generation": self.f6.data["active_generation"], "f5_state_generation": self.f6.f5.f4.data["active_state"], "f7_generation": self.data["active_generation"], "tool_registry_hash": self.data["tool_registry_hash"], "filesystem_manifest_hash": digest(details["input_manifest"]), "required_disclosures": list(self.data["root"]["required_disclosures"]), "mutation_performed": False}
        token = digest(("f7-confirmation/1", request["tenant_id"], request["reality_id"], request["session_id"], source_hash, digest(body))); body["confirmation_token"] = token; body["preview_hash"] = digest(body)
        self.data["pending"][token] = {"status": "pending", "request": request, "source_hash": source_hash, "preview": body}; bundle = self._bundle("preview", request["session_id"], body); result = {"disposition": "preview", "preview": body, "response_text": render(bundle), "claim_audit": audit(bundle, render(bundle))}; self.data["requests"][request["request_id"]] = {"source_hash": source_hash, "result": result}; self.data["events"].append({"action_id": action_id, "status": "preview"}); self._write(); return deepcopy(result)

    def _validate_args(self, tool: str, args: dict) -> dict:
        value = deepcopy(args)
        for name, item in value.items():
            if name == "suffixes":
                if not isinstance(item, list) or not all(isinstance(row, str) for row in item): raise ValueError("TOOL_ARGUMENT_TYPE_INVALID")
            elif name in {"offset", "maximum_bytes"}:
                if not isinstance(item, int): raise ValueError("TOOL_ARGUMENT_TYPE_INVALID")
            elif not isinstance(item, str): raise ValueError("TOOL_ARGUMENT_TYPE_INVALID")
        return value

    def confirm(self, token: str, *, tenant_id: str, reality_id: str, session_id: str) -> dict:
        self._context(tenant_id, reality_id, session_id); row = self.data["pending"].get(token)
        if not row or row["status"] != "pending": raise ValueError("ACTION_TOKEN_INVALID")
        request, pre = row["request"], row["preview"]
        if (request["tenant_id"], request["reality_id"], request["session_id"]) != (tenant_id, reality_id, session_id): raise ValueError("ACTION_TOKEN_SCOPE_INVALID")
        if pre["root_generation"] != self.data["root_generation"] or pre["f7_generation"] != self.data["active_generation"] or pre["f6_generation"] != self.f6.data["active_generation"] or pre["f5_state_generation"] != self.f6.f5.f4.data["active_state"] or pre["tool_registry_hash"] != self.data["tool_registry_hash"]: row["status"] = "stale"; self._write(); raise ValueError("ACTION_STALE")
        tool, args = request["tool_id"], request["arguments"]
        try: fresh = tool_preview(self.action_root, tool, args, self.data["root"]["tool_limits"], self.data["root"]["allowed_prefixes"])
        except ValueError as error:
            row["status"] = "stale"; self._write(); raise ValueError("ACTION_STALE") from error
        if fresh != {key: pre[key] for key in ("resolved_target", "input_manifest", "expected_effect", "resource_usage")}: row["status"] = "stale"; self._write(); raise ValueError("ACTION_STALE")
        backup = None; target = None
        if tool in {"fs.create_text", "fs.patch_exact"}:
            target = confined(self.action_root, args["path"], self.data["root"]["tool_limits"], self.data["root"]["allowed_prefixes"], create=tool == "fs.create_text")
            backup = target.read_bytes() if target.exists() else None
            self.data["journal"] = {"journal_revision": "f7-action-journal/1", "status": "prepared", "token": token, "tool_id": tool, "target": str(target), "backup": None if backup is None else backup.hex()}; self._write()
        try:
            output = execute(self.action_root, tool, args, self.data["root"]["tool_limits"], self.data["root"]["allowed_prefixes"], pre)
            receipt = {"receipt_revision": "f7-action-receipt/1", "action_id": pre["action_id"], "tool_id": tool, "status": "succeeded", "canonical_arguments_hash": digest(args), "input_manifest_hash": pre["filesystem_manifest_hash"], "output": output["output"], "output_hash": digest(output["output"]), "file_hash_before": output["file_hash_before"], "file_hash_after": output["file_hash_after"], "resource_usage": output["resource_usage"], "root_generation": self.data["root_generation"], "f6_generation": self.f6.data["active_generation"]}; receipt["verification_certificate"] = digest(receipt)
            if self.data["journal"]: self.data["journal"]["status"] = "tool_committed"; self._write()
            observation = "f7:observation:" + receipt["verification_certificate"]; f5_result = self.f6.f5.turn({"turn_revision": "controlled-conversation/1", "turn_id": "f7:" + pre["action_id"], "tenant_id": tenant_id, "reality_id": reality_id, "session_id": session_id, "text": f'Assume for this session: positive "{observation}".'})
            if f5_result["disposition"] != "committed" or not self.f6.f5.verify()["verified"]: raise ValueError("OBSERVATION_COMMIT_FAILED")
        except Exception:
            if target:
                if backup is None and target.exists(): target.unlink()
                elif backup is not None: target.write_bytes(backup)
            self.data["journal"] = None; self._write(); raise
        self.data["journal"] = None; row["status"] = "used"; self.data["receipts"][pre["action_id"]] = receipt; self.data["observations"][observation] = {"session_id": session_id, "receipt": receipt, "f5_state": self.f6.f5.f4.data["active_state"]}; self._publish(pre["action_id"]); bundle = self._bundle("succeeded", session_id, receipt); text = render(bundle); result = {"disposition": "succeeded", "receipt": receipt, "response_text": text, "claim_audit": audit(bundle, text), "f7_generation": self.data["active_generation"]}; self._write(); return deepcopy(result)

    def cancel(self, token: str, *, tenant_id: str, reality_id: str, session_id: str) -> dict:
        self._context(tenant_id, reality_id, session_id); row = self.data["pending"].get(token)
        if not row or row["status"] != "pending": raise ValueError("ACTION_TOKEN_INVALID")
        request = row["request"]
        if request["session_id"] != session_id: raise ValueError("ACTION_TOKEN_SCOPE_INVALID")
        row["status"] = "cancelled"; bundle = self._bundle("cancelled", session_id, {}); text = render(bundle); self._write(); return {"disposition": "cancelled", "response_text": text, "claim_audit": audit(bundle, text)}

    def turn(self, turn: dict) -> dict:
        required = {"turn_revision", "turn_id", "tenant_id", "reality_id", "session_id", "text"}
        if not required <= set(turn) or turn["turn_revision"] != "natural-conversation/1": raise ValueError("TURN_INVALID")
        self._context(turn["tenant_id"], turn["reality_id"], turn["session_id"])
        text = turn["text"].strip()
        if text.startswith("confirm-action "): return self.confirm(text.split(" ", 1)[1], tenant_id=turn["tenant_id"], reality_id=turn["reality_id"], session_id=turn["session_id"])
        if text.startswith("cancel-action "): return self.cancel(text.split(" ", 1)[1], tenant_id=turn["tenant_id"], reality_id=turn["reality_id"], session_id=turn["session_id"])
        advisor = self.advisor or NaturalAdvisor(QwenBridge(self.snapshot))
        try: proposal = advisor.propose(turn["text"])
        except ValueError as error: return {"disposition": "clarification_required", "reason": str(error), "response_text": render(self._bundle("clarification_required", turn["session_id"], {}))}
        if proposal is None: return self.f6.turn(turn)
        primary = self.f6.f5.f4.data["primaries"][self.f6.f5.f4.data["active_root"]]["source"]
        primary_permits = any(row.get("atom") == "f7:policy:tool-suggestion:permitted" and row.get("polarity") == "positive" for row in primary["units"])
        if not self.data["root"]["suggestions_enabled"] or not primary_permits: return {"disposition": "clarification_required", "reason": "TOOL_SUGGESTION_NOT_PERMITTED", "response_text": render(self._bundle("clarification_required", turn["session_id"], {}))}
        request = {"action_request_revision": "f7-action-request/1", "request_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "tool_id": proposal["tool_id"], "arguments": proposal["arguments"], "expected_f7_generation": self.data["active_generation"]}
        result = self.preview(request); result["natural_proposal"] = proposal; return result

    def _bundle(self, disposition: str, session: str, source: dict) -> dict:
        bundle = {"bundle_revision": "f7-authorized-action/1", "disposition": disposition, "tenant_id": self.data["tenant_id"], "reality_id": self.data["reality_id"], "session_id": session}
        if disposition == "preview": bundle.update(tool_id=source["tool_id"], arguments=source["arguments"], confirmation_token=source["confirmation_token"])
        elif disposition == "succeeded": bundle.update(tool_id=source["tool_id"], output_hash=source["output_hash"])
        bundle["authorization_hash"] = digest(bundle); return bundle

    def _publish(self, event: str) -> None:
        parent = self.data["active_generation"]; generation = digest(("f7-generation/1", parent, self.data["root_generation"], self.f6.f5.f4.data["active_state"], digest(self.data["receipts"]), event)); self.data["generations"][generation] = {"parent": parent, "event": event, "f5_state": self.f6.f5.f4.data["active_state"], "receipts_hash": digest(self.data["receipts"])}; self.data["active_generation"] = generation; self._write()

    def _recover(self) -> None:
        journal = self.data["journal"]; target = Path(journal["target"]); backup = journal["backup"]
        if backup is None:
            if target.exists(): target.unlink()
        else: target.write_bytes(bytes.fromhex(backup))
        self.data["journal"] = None; self._write()

    def inspect(self, session_id: str | None = None) -> dict:
        statuses = {status: sum(1 for row in self.data["pending"].values() if row["status"] == status) for status in ("pending", "used", "cancelled", "stale")}; observations = [row for row in self.data["observations"].values() if session_id is None or row["session_id"] == session_id]
        return {"f7_generation": self.data["active_generation"], "f7_root_generation": self.data["root_generation"], "f6_generation": self.f6.data["active_generation"], "f5_state": self.f6.f5.f4.data.get("active_state"), "action_root": self.data["action_root"], "tool_registry_hash": self.data["tool_registry_hash"], "statuses": statuses, "receipts": len(self.data["receipts"]), "secondary_observations": len(observations), "journal": self.data["journal"], "verification": self.verify()}
    def explain(self, action_id: str) -> dict:
        if action_id not in self.data["receipts"]: raise ValueError("ACTION_UNKNOWN")
        receipt = self.data["receipts"][action_id]; pending = next(row for row in self.data["pending"].values() if row["preview"]["action_id"] == action_id); return {"request": pending["request"], "preview": pending["preview"], "receipt": receipt, "observation": next(row for row in self.data["observations"].values() if row["receipt"]["action_id"] == action_id)}
    def activate_generation(self, generation: str) -> None:
        if generation not in self.data["generations"]: raise ValueError("F7_GENERATION_UNKNOWN")
        if self.data["generations"][generation]["f5_state"] != self.f6.f5.f4.data["active_state"]: raise ValueError("F7_GENERATION_EXTERNAL_STATE_MISMATCH")
        self.data["active_generation"] = generation; self._write()
    def verify(self) -> dict:
        receipts_ok = all(row.get("verification_certificate") == digest({key: value for key, value in row.items() if key != "verification_certificate"}) for row in self.data.get("receipts", {}).values())
        expected_observations = {"f7:observation:" + row["verification_certificate"] for row in self.data.get("receipts", {}).values()}
        observation_keys = set(self.data.get("observations", {})); active_labels = {row["label"] for row in self.f6.f5.data.get("occurrences", {}).values() if row.get("active") and row.get("tier") == "secondary"}
        observations_ok = observation_keys == expected_observations and observation_keys <= active_labels and all(row.get("receipt", {}).get("verification_certificate") == key.removeprefix("f7:observation:") for key, row in self.data.get("observations", {}).items())
        root_ok = False
        try:
            from ltm_r2.codec import unpack_program
            root_program = unpack_program(self.workspace / "root-mumbranes"); root_ok = root_program.substrate_sha256 == self.data.get("root_program_hash") and root_program.archive_sha256 == self.data.get("root_archive_hash")
        except Exception: root_ok = False
        f5 = self.f6.f5.verify(); ok = self.data.get("revision") == REVISION and self.data.get("active_generation") in self.data.get("generations", {}) and self.data.get("journal") is None and root_ok and receipts_ok and observations_ok and f5["verified"]
        return {"verified": bool(ok), "f7_generation": self.data.get("active_generation"), "root_mumbranes_verified": root_ok, "receipts_verified": receipts_ok, "observations_verified": observations_ok, "f5": f5, "state_hash": digest(self.data)}
