"""Persistent Root-authorized bounded F8 plan runtime."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

from ltm_four_level_f7.runtime import ToolAgencyRuntime
from ltm_four_level_f7.contracts import REQUIRED, digest, canonical
from ltm_four_level_f6.model import QwenBridge, default_snapshot

from .contracts import FLOORS, REVISION, SELECTORS, TOOLS, WRITES, validate_plan_request
from .root_ir import compile_root_mumbranes
from .selectors import resolve
from .templates import primary_source, root_template
from .natural import NaturalPlanAdvisor


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    candidate = path.with_suffix(path.suffix + ".tmp")
    candidate.write_text(canonical(value)); candidate.replace(path)


class PlanningRuntime:
    def __init__(self, workspace: str | Path, *, advisor=None, snapshot: str | Path | None = None, tool_runtime_cls=ToolAgencyRuntime, tool_runtime_kwargs=None):
        self.workspace = Path(workspace); self.state_path = self.workspace / "f8.json"; self.f7_path = self.workspace / "f7"; self.advisor = advisor; self.snapshot = Path(snapshot) if snapshot else default_snapshot()
        self.data = json.loads(self.state_path.read_text()) if self.state_path.exists() else {
            "revision": REVISION, "tenant_id": None, "reality_id": None, "root": None,
            "root_generation": None, "root_program_hash": None, "root_archive_hash": None,
            "plan_contract_hash": None, "active_generation": None, "generations": {},
            "requests": {}, "plans": {}, "pending": {}, "pending_writes": {},
            "step_receipts": {}, "plan_receipts": {}, "journal": None, "events": [],
        }
        self.f7 = tool_runtime_cls(self.f7_path, snapshot=self.snapshot, **(tool_runtime_kwargs or {}))
        if self.data.get("journal"): self._recover()

    @property
    def contract(self) -> dict: return self.data["root"]["plan_contract"]
    def _write(self) -> None: _atomic(self.state_path, self.data)

    def init(self, action_root: str | Path, root: dict | None = None, primary: dict | None = None, *, verify_weights: bool = False) -> dict:
        if self.data["active_generation"] is not None: raise ValueError("ALREADY_INITIALIZED")
        root = deepcopy(root or root_template()); self._validate_root(root)
        self.workspace.mkdir(parents=True, exist_ok=True)
        program, manifest = compile_root_mumbranes(root, self.workspace / "root-mumbranes")
        info = self.f7.init(action_root, root["base_root"], primary or primary_source(), verify_weights=verify_weights)
        root_generation = digest(("f8-root-generation/1", self.f7.data["root_generation"], program.substrate_sha256, program.archive_sha256, manifest))
        self.data.update(tenant_id=self.f7.data["tenant_id"], reality_id=self.f7.data["reality_id"], root=root, root_generation=root_generation, root_program_hash=program.substrate_sha256, root_archive_hash=program.archive_sha256, plan_contract_hash=digest(root["plan_contract"]))
        self._publish("init")
        return {**info, "f8_generation": self.data["active_generation"], "f8_root_generation": root_generation, "plan_contract_hash": self.data["plan_contract_hash"]}

    def _validate_root(self, root: dict) -> None:
        required = {"root_revision", "profile_id", "base_root", "plan_contract", "required_disclosures", "suggestions_enabled", "natural_confidence", "natural_margin"}
        if set(root) != required or root["root_revision"] != "f8-root/1" or not isinstance(root["profile_id"], str) or not root["profile_id"]:
            raise ValueError("F8_ROOT_INCOMPLETE")
        contract = root["plan_contract"]
        required_contract = set(FLOORS) | {"enabled", "topology", "planned_writes", "write_position", "read_compute_delegation", "write_confirmation", "failure_policy", "automatic_retry", "permitted_tools", "permitted_selectors"}
        if not isinstance(contract, dict) or set(contract) != required_contract:
            raise ValueError("F8_ROOT_CONTRACT_INCOMPLETE")
        fixed = {"topology": "linear", "write_position": "final_only", "read_compute_delegation": "plan_confirmation", "write_confirmation": "separate_exact_token", "failure_policy": "stop_and_preserve", "automatic_retry": False}
        if any(contract[key] != value for key, value in fixed.items()) or not isinstance(contract["enabled"], bool) or not isinstance(contract["planned_writes"], bool):
            raise ValueError("F8_ROOT_UNSAFE")
        for key, ceiling in FLOORS.items():
            value = contract[key]
            if not isinstance(value, int) or isinstance(value, bool) or value < 1 or value > ceiling: raise ValueError("F8_ROOT_LIMIT_UNSAFE")
        if not isinstance(contract["permitted_tools"], list) or not set(contract["permitted_tools"]) <= set(TOOLS) or len(contract["permitted_tools"]) != len(set(contract["permitted_tools"])): raise ValueError("F8_ROOT_TOOLS_UNSAFE")
        if not isinstance(contract["permitted_selectors"], list) or not set(contract["permitted_selectors"]) <= SELECTORS or len(contract["permitted_selectors"]) != len(set(contract["permitted_selectors"])): raise ValueError("F8_ROOT_SELECTORS_UNSAFE")
        if not isinstance(root["required_disclosures"], list) or not isinstance(root["suggestions_enabled"], bool): raise ValueError("F8_ROOT_UNSAFE")

    def _context(self, tenant: str, reality: str, session: str) -> None:
        if (tenant, reality) != (self.data["tenant_id"], self.data["reality_id"]) or not isinstance(session, str) or not session: raise ValueError("PLAN_ISOLATION")

    def preview_plan(self, request: dict) -> dict:
        if not self.contract["enabled"]: raise ValueError("PLANNING_DISABLED")
        request = validate_plan_request(request, self.contract); self._context(request["tenant_id"], request["reality_id"], request["session_id"])
        if request.get("expected_f8_generation") not in {None, self.data["active_generation"]}: raise ValueError("F8_COMPARE_AND_SWAP_FAILED")
        source_hash = digest(request); prior = self.data["requests"].get(request["request_id"])
        if prior:
            if prior["source_hash"] != source_hash: raise ValueError("PLAN_REQUEST_REUSE_CONFLICT")
            return deepcopy(prior["result"])
        plan_id = digest(("f8-plan/1", source_hash, self.data["root_generation"], self.data["plan_contract_hash"]))
        dependencies = [{"step_id": step["step_id"], "argument": name, "depends_on": expression["binding"]["step_id"]} for step in request["steps"] for name, expression in step["arguments"].items() if "binding" in expression]
        body = {
            "preview_revision": "f8-plan-preview/1", "plan_id": plan_id, "purpose": request["purpose"], "steps": request["steps"], "dependency_map": dependencies,
            "maximum_effects": {"actions": len(request["steps"]), "writes": sum(step["tool_id"] in WRITES for step in request["steps"])},
            "root_generation": self.data["root_generation"], "f8_generation": self.data["active_generation"], "f7_generation": self.f7.data["active_generation"], "f6_generation": self.f7.f6.data["active_generation"],
            "f5_state_generation": self.f7.f6.f5.f4.data["active_state"], "tool_registry_hash": self.f7.data["tool_registry_hash"], "plan_contract_hash": self.data["plan_contract_hash"],
            "required_disclosures": self.data["root"]["required_disclosures"], "failure_policy": "stop_and_preserve", "write_confirmation_required": any(step["tool_id"] in WRITES for step in request["steps"]), "mutation_performed": False,
        }
        token = digest(("f8-plan-confirmation/1", request["tenant_id"], request["reality_id"], request["session_id"], source_hash, digest(body)))
        body["confirmation_token"] = token; body["preview_hash"] = digest(body)
        row = {"plan_id": plan_id, "request": request, "source_hash": source_hash, "status": "previewed", "completed_steps": [], "step_receipts": {}, "preview": body, "failure": None, "write_checkpoint": None}
        self.data["plans"][plan_id] = row; self.data["pending"][token] = {"status": "pending", "plan_id": plan_id}
        result = {"disposition": "preview", "preview": body, "response_text": f'Plan {plan_id[:12]} is ready for exact confirmation; nothing has executed.'}
        self.data["requests"][request["request_id"]] = {"source_hash": source_hash, "result": result}; self.data["events"].append({"plan_id": plan_id, "status": "previewed"}); self._write(); return deepcopy(result)

    def confirm_plan(self, token: str, *, tenant_id: str, reality_id: str, session_id: str) -> dict:
        self._context(tenant_id, reality_id, session_id); pending = self.data["pending"].get(token)
        if not pending or pending["status"] != "pending": raise ValueError("PLAN_TOKEN_INVALID")
        plan = self.data["plans"][pending["plan_id"]]; request, preview = plan["request"], plan["preview"]
        if (request["tenant_id"], request["reality_id"], request["session_id"]) != (tenant_id, reality_id, session_id): raise ValueError("PLAN_TOKEN_SCOPE_INVALID")
        if not self._lineage_matches(preview): pending["status"] = "stale"; plan["status"] = "stale"; self._publish("stale:" + plan["plan_id"]); raise ValueError("PLAN_STALE")
        pending["status"] = "used"; plan["status"] = "running"; self._write()
        return self._execute_remaining(plan)

    def _execute_remaining(self, plan: dict) -> dict:
        receipts = plan["step_receipts"]
        for step in plan["request"]["steps"][len(plan["completed_steps"]):]:
            try:
                arguments = {name: resolve(expression, receipts, self.contract) for name, expression in step["arguments"].items()}
                request = {"action_request_revision": "f7-action-request/1", "request_id": "f8:" + plan["plan_id"] + ":" + step["step_id"], "tenant_id": plan["request"]["tenant_id"], "reality_id": plan["request"]["reality_id"], "session_id": plan["request"]["session_id"], "tool_id": step["tool_id"], "arguments": arguments, "expected_f7_generation": self.f7.data["active_generation"]}
                self.data["journal"] = {"journal_revision": "f8-step-journal/1", "plan_id": plan["plan_id"], "step_id": step["step_id"], "f7_generation_before": self.f7.data["active_generation"]}; self._write()
                f7_preview = self.f7.preview(request)
                if f7_preview["preview"]["tool_id"] != step["tool_id"] or f7_preview["preview"]["arguments"] != arguments: raise ValueError("F7_PREVIEW_MISMATCH")
                if step["tool_id"] in WRITES:
                    return self._await_write(plan, step, arguments, f7_preview)
                result = self.f7.confirm(f7_preview["preview"]["confirmation_token"], tenant_id=request["tenant_id"], reality_id=request["reality_id"], session_id=request["session_id"])
                receipt = result["receipt"]
                if receipt["tool_id"] != step["tool_id"] or receipt["canonical_arguments_hash"] != digest(arguments) or not self.f7.verify()["verified"]: raise ValueError("F7_RECEIPT_MISMATCH")
                step_receipt = {"step_receipt_revision": "f8-step-receipt/1", "plan_id": plan["plan_id"], "step_id": step["step_id"], "tool_id": step["tool_id"], "resolved_arguments_hash": digest(arguments), "f7_action_id": receipt["action_id"], "f7_receipt_hash": receipt["verification_certificate"], "output_hash": receipt["output_hash"], "status": "succeeded"}
                step_receipt["verification_certificate"] = digest(step_receipt)
                receipts[step["step_id"]] = receipt; plan["completed_steps"].append(step["step_id"]); self.data["step_receipts"][step_receipt["verification_certificate"]] = step_receipt; self.data["journal"] = None; self._write()
            except Exception as error:
                self.data["journal"] = None; plan["status"] = "failed"; plan["failure"] = f"{type(error).__name__}:{error}"; self._publish("failed:" + plan["plan_id"])
                return {"disposition": "failed", "plan_id": plan["plan_id"], "completed_steps": list(plan["completed_steps"]), "failed_step": step["step_id"], "reason": plan["failure"], "response_text": f'Plan stopped at {step["step_id"]}; earlier verified results were preserved and no later step executed.'}
        return self._complete(plan)

    def _await_write(self, plan: dict, step: dict, arguments: dict, f7_result: dict) -> dict:
        plan["status"] = "awaiting_write_confirmation"; self.data["journal"] = None; self._publish("awaiting-write:" + plan["plan_id"])
        f7_preview = f7_result["preview"]
        body = {"write_checkpoint_revision": "f8-write-checkpoint/1", "plan_id": plan["plan_id"], "step_id": step["step_id"], "tool_id": step["tool_id"], "resolved_arguments": arguments, "resolved_arguments_hash": digest(arguments), "f7_preview": f7_preview, "supporting_receipts": [row["verification_certificate"] for row in plan["step_receipts"].values()], "root_generation": self.data["root_generation"], "f8_generation": self.data["active_generation"], "f7_generation": self.f7.data["active_generation"], "f6_generation": self.f7.f6.data["active_generation"], "f5_state_generation": self.f7.f6.f5.f4.data["active_state"], "mutation_performed": False}
        token = digest(("f8-write-confirmation/1", plan["request"]["tenant_id"], plan["request"]["reality_id"], plan["request"]["session_id"], digest(body)))
        body["confirmation_token"] = token; body["checkpoint_hash"] = digest(body); plan["write_checkpoint"] = body; self.data["pending_writes"][token] = {"status": "pending", "plan_id": plan["plan_id"]}; self._write()
        return {"disposition": "awaiting_write_confirmation", "plan_id": plan["plan_id"], "completed_steps": list(plan["completed_steps"]), "write_checkpoint": body, "response_text": "The read/compute steps completed. The exact final write requires its separate confirmation token; no write has occurred."}

    def confirm_plan_write(self, token: str, *, tenant_id: str, reality_id: str, session_id: str) -> dict:
        self._context(tenant_id, reality_id, session_id); pending = self.data["pending_writes"].get(token)
        if not pending or pending["status"] != "pending": raise ValueError("PLAN_WRITE_TOKEN_INVALID")
        plan = self.data["plans"][pending["plan_id"]]; checkpoint = plan["write_checkpoint"]; request = plan["request"]
        if (request["tenant_id"], request["reality_id"], request["session_id"]) != (tenant_id, reality_id, session_id): raise ValueError("PLAN_WRITE_TOKEN_SCOPE_INVALID")
        if checkpoint["root_generation"] != self.data["root_generation"] or checkpoint["f8_generation"] != self.data["active_generation"] or checkpoint["f7_generation"] != self.f7.data["active_generation"] or checkpoint["f6_generation"] != self.f7.f6.data["active_generation"] or checkpoint["f5_state_generation"] != self.f7.f6.f5.f4.data["active_state"]:
            pending["status"] = "stale"; plan["status"] = "stale"; self._publish("write-stale:" + plan["plan_id"]); raise ValueError("PLAN_WRITE_STALE")
        try:
            result = self.f7.confirm(checkpoint["f7_preview"]["confirmation_token"], tenant_id=tenant_id, reality_id=reality_id, session_id=session_id)
            receipt = result["receipt"]
            if receipt["canonical_arguments_hash"] != checkpoint["resolved_arguments_hash"] or not self.f7.verify()["verified"]: raise ValueError("F7_WRITE_RECEIPT_MISMATCH")
            step_id = checkpoint["step_id"]; plan["step_receipts"][step_id] = receipt; plan["completed_steps"].append(step_id); pending["status"] = "used"
            step_receipt = {"step_receipt_revision": "f8-step-receipt/1", "plan_id": plan["plan_id"], "step_id": step_id, "tool_id": receipt["tool_id"], "resolved_arguments_hash": checkpoint["resolved_arguments_hash"], "f7_action_id": receipt["action_id"], "f7_receipt_hash": receipt["verification_certificate"], "output_hash": receipt["output_hash"], "status": "succeeded"}; step_receipt["verification_certificate"] = digest(step_receipt); self.data["step_receipts"][step_receipt["verification_certificate"]] = step_receipt
        except Exception as error:
            pending["status"] = "stale"; plan["status"] = "failed"; plan["failure"] = f"{type(error).__name__}:{error}"; self._publish("write-failed:" + plan["plan_id"])
            return {"disposition": "failed", "plan_id": plan["plan_id"], "completed_steps": list(plan["completed_steps"]), "failed_step": checkpoint["step_id"], "reason": plan["failure"], "response_text": "The final write was not accepted; earlier verified results remain preserved."}
        return self._complete(plan)

    def _complete(self, plan: dict) -> dict:
        body = {"plan_receipt_revision": "f8-plan-receipt/1", "plan_id": plan["plan_id"], "status": "completed", "completed_steps": list(plan["completed_steps"]), "f7_receipts": [row["verification_certificate"] for row in plan["step_receipts"].values()], "root_generation": self.data["root_generation"], "plan_contract_hash": self.data["plan_contract_hash"], "f7_generation": self.f7.data["active_generation"], "f5_state_before_observation": self.f7.f6.f5.f4.data["active_state"]}
        body["verification_certificate"] = digest(body); observation = "f8:plan-completed:" + body["verification_certificate"]
        f5 = self.f7.f6.f5.turn({"turn_revision": "controlled-conversation/1", "turn_id": "f8:" + plan["plan_id"], "tenant_id": plan["request"]["tenant_id"], "reality_id": plan["request"]["reality_id"], "session_id": plan["request"]["session_id"], "text": f'Assume for this session: positive "{observation}".'})
        if f5["disposition"] != "committed" or not self.f7.f6.f5.verify()["verified"]: raise ValueError("PLAN_OBSERVATION_COMMIT_FAILED")
        plan["status"] = "completed"; plan["plan_receipt"] = body; self.data["plan_receipts"][body["verification_certificate"]] = body; self._publish("completed:" + plan["plan_id"])
        return {"disposition": "completed", "plan_id": plan["plan_id"], "completed_steps": list(plan["completed_steps"]), "plan_receipt": body, "f8_generation": self.data["active_generation"], "response_text": f'Plan completed with {len(plan["completed_steps"])} independently verified step(s).'}

    def cancel_plan(self, token: str, *, tenant_id: str, reality_id: str, session_id: str) -> dict:
        self._context(tenant_id, reality_id, session_id)
        bucket = self.data["pending"] if token in self.data["pending"] else self.data["pending_writes"]
        row = bucket.get(token)
        if not row or row["status"] != "pending": raise ValueError("PLAN_TOKEN_INVALID")
        plan = self.data["plans"][row["plan_id"]]
        if plan["request"]["session_id"] != session_id: raise ValueError("PLAN_TOKEN_SCOPE_INVALID")
        row["status"] = "cancelled"; plan["status"] = "cancelled"; self._publish("cancelled:" + plan["plan_id"])
        return {"disposition": "cancelled", "plan_id": plan["plan_id"], "completed_steps": list(plan["completed_steps"]), "response_text": "The remaining plan was cancelled; completed verified observations were preserved."}

    def turn(self, turn: dict) -> dict:
        required = {"turn_revision", "turn_id", "tenant_id", "reality_id", "session_id", "text"}
        if not required <= set(turn) or turn["turn_revision"] != "natural-conversation/1": raise ValueError("TURN_INVALID")
        self._context(turn["tenant_id"], turn["reality_id"], turn["session_id"]); text = turn["text"].strip()
        if text.startswith("confirm-plan-write "): return self.confirm_plan_write(text.split(" ", 1)[1], tenant_id=turn["tenant_id"], reality_id=turn["reality_id"], session_id=turn["session_id"])
        if text.startswith("confirm-plan "): return self.confirm_plan(text.split(" ", 1)[1], tenant_id=turn["tenant_id"], reality_id=turn["reality_id"], session_id=turn["session_id"])
        if text.startswith("cancel-plan "): return self.cancel_plan(text.split(" ", 1)[1], tenant_id=turn["tenant_id"], reality_id=turn["reality_id"], session_id=turn["session_id"])
        advisor = self.advisor or NaturalPlanAdvisor(QwenBridge(self.snapshot))
        try: proposal = advisor.propose(turn["text"])
        except (ValueError, RuntimeError) as error: return {"disposition": "clarification_required", "reason": str(error), "response_text": "I could not verify one bounded plan from that request; no action was taken."}
        if proposal is None: return self.f7.turn(turn)
        primary = self.f7.f6.f5.f4.data["primaries"][self.f7.f6.f5.f4.data["active_root"]]["source"]
        permitted = any(row.get("atom") == "f8:policy:plan-suggestion:permitted" and row.get("polarity") == "positive" for row in primary["units"])
        if not self.data["root"]["suggestions_enabled"] or not permitted: return {"disposition": "clarification_required", "reason": "PLAN_SUGGESTION_NOT_PERMITTED", "response_text": "This instance does not permit plan suggestions; no action was taken."}
        request = {"plan_request_revision": "f8-plan-request/1", "request_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "purpose": proposal["purpose"], "steps": proposal["steps"], "expected_f8_generation": self.data["active_generation"]}
        try: result = self.preview_plan(request)
        except ValueError as error: return {"disposition": "clarification_required", "reason": str(error), "response_text": "The proposed plan did not pass the Root contract; no action was taken."}
        result["natural_proposal"] = proposal; return result

    def _lineage_matches(self, preview: dict) -> bool:
        return preview["root_generation"] == self.data["root_generation"] and preview["f8_generation"] == self.data["active_generation"] and preview["f7_generation"] == self.f7.data["active_generation"] and preview["f6_generation"] == self.f7.f6.data["active_generation"] and preview["f5_state_generation"] == self.f7.f6.f5.f4.data["active_state"] and preview["tool_registry_hash"] == self.f7.data["tool_registry_hash"]

    def _publish(self, event: str) -> None:
        parent = self.data["active_generation"]
        generation = digest(("f8-generation/1", parent, self.data["root_generation"], self.f7.data["active_generation"], self.f7.f6.f5.f4.data["active_state"], digest({key: row["status"] for key, row in self.data["plans"].items()}), digest(self.data["plan_receipts"]), event))
        self.data["generations"][generation] = {"parent": parent, "event": event, "f7_generation": self.f7.data["active_generation"], "f5_state": self.f7.f6.f5.f4.data["active_state"], "plans_hash": digest({key: row["status"] for key, row in self.data["plans"].items()}), "receipts_hash": digest(self.data["plan_receipts"])}
        self.data["active_generation"] = generation; self.data["events"].append({"generation": generation, "event": event}); self._write()

    def _recover(self) -> None:
        journal = self.data["journal"]; plan = self.data.get("plans", {}).get(journal.get("plan_id"))
        if plan and plan.get("status") == "running": plan["status"] = "interrupted"; plan["failure"] = "INTERRUPTED_REQUIRES_NEW_PREVIEW"
        self.data["journal"] = None; self._write()

    def inspect(self, session_id: str | None = None) -> dict:
        plans = [row for row in self.data["plans"].values() if session_id is None or row["request"]["session_id"] == session_id]
        statuses = {status: sum(row["status"] == status for row in plans) for status in ("previewed", "running", "awaiting_write_confirmation", "completed", "failed", "cancelled", "stale", "interrupted")}
        return {"f8_generation": self.data["active_generation"], "f8_root_generation": self.data["root_generation"], "f7_generation": self.f7.data["active_generation"], "f6_generation": self.f7.f6.data["active_generation"], "f5_state": self.f7.f6.f5.f4.data.get("active_state"), "plan_contract_hash": self.data["plan_contract_hash"], "statuses": statuses, "step_receipts": len(self.data["step_receipts"]), "plan_receipts": len(self.data["plan_receipts"]), "journal": self.data["journal"], "verification": self.verify()}

    def explain(self, plan_id: str) -> dict:
        if plan_id not in self.data["plans"]: raise ValueError("PLAN_UNKNOWN")
        row = deepcopy(self.data["plans"][plan_id]); row["f7_actions"] = [self.f7.explain(receipt["action_id"]) for receipt in row["step_receipts"].values()]
        return row

    def activate_generation(self, generation: str) -> None:
        if generation not in self.data["generations"]: raise ValueError("F8_GENERATION_UNKNOWN")
        row = self.data["generations"][generation]
        if row["f7_generation"] != self.f7.data["active_generation"] or row["f5_state"] != self.f7.f6.f5.f4.data["active_state"]: raise ValueError("F8_GENERATION_EXTERNAL_STATE_MISMATCH")
        self.data["active_generation"] = generation; self._write()

    def verify(self) -> dict:
        root_ok = False
        try:
            from ltm_r2.codec import unpack_program
            program = unpack_program(self.workspace / "root-mumbranes"); root_ok = program.substrate_sha256 == self.data.get("root_program_hash") and program.archive_sha256 == self.data.get("root_archive_hash")
        except Exception: root_ok = False
        step_ok = all(row.get("verification_certificate") == digest({key: value for key, value in row.items() if key != "verification_certificate"}) for row in self.data.get("step_receipts", {}).values())
        plan_ok = all(row.get("verification_certificate") == digest({key: value for key, value in row.items() if key != "verification_certificate"}) for row in self.data.get("plan_receipts", {}).values())
        references_ok = all(all(step in row["step_receipts"] for step in row["completed_steps"]) and row["status"] != "completed" or (row.get("plan_receipt", {}).get("verification_certificate") in self.data["plan_receipts"]) for row in self.data.get("plans", {}).values())
        f7 = self.f7.verify(); ok = self.data.get("revision") == REVISION and self.data.get("active_generation") in self.data.get("generations", {}) and self.data.get("journal") is None and root_ok and step_ok and plan_ok and references_ok and f7["verified"]
        return {"verified": bool(ok), "f8_generation": self.data.get("active_generation"), "root_mumbranes_verified": root_ok, "step_receipts_verified": step_ok, "plan_receipts_verified": plan_ok, "references_verified": references_ok, "f7": f7, "state_hash": digest(self.data)}
