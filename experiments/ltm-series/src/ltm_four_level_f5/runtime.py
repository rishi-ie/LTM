"""Persistent controlled-conversation adapter over the qualified F4 runtime."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any

from ltm_r2.codec import digest
from ltm_four_level_f4.core import compile_document, semantic_document_hash
from ltm_four_level_f4.runtime import RealityRuntime

from .parser import ParsedTurn, atom_id, parse, proposal_view
from .render import audit, render


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(".tmp")
    candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)); candidate.replace(path)


class ConversationalRuntime:
    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace); self.f4 = RealityRuntime(self.workspace / "f4"); self.ledger_path = self.workspace / "adapter.json"
        self.data = json.loads(self.ledger_path.read_text()) if self.ledger_path.exists() else {"revision": "controlled-conversation/1", "turns": {}, "labels": {}, "occurrences": {}, "pending": {}, "continuations": {}, "styles": {}, "events": []}

    def _write(self): _atomic(self.ledger_path, self.data)

    def init(self, root: dict, primary: dict) -> dict:
        if self.f4.data["active_root"] is not None: raise ValueError("ALREADY_INITIALIZED")
        root_info = self.f4.bootstrap(root); primary_info = self.f4.compile_primary(primary); self._write()
        return {**root_info, "primary_generation": primary_info["primary_generation"], "state_generation": self.f4.data["active_state"]}

    def _identity(self) -> str:
        primary = self.f4.data["primaries"][self.f4.data["active_root"]]["source"]
        row = next((row for row in primary["units"] if row["kind"] == "identity"), None)
        if row is None: raise ValueError("PRIMARY_IDENTITY_MISSING")
        return str(row["name"])

    def _default_style(self) -> str:
        primary = self.f4.data["primaries"][self.f4.data["active_root"]]["source"]
        for row in primary["units"]:
            if row.get("kind") == "conversation_policy" and str(row.get("atom", "")).startswith("f5:policy:style:"):
                return str(row["atom"]).rsplit(":", 1)[-1]
        return "brief"

    def _style(self, session: str) -> str: return self.data["styles"].get(session, self._default_style())

    def _validate_turn(self, turn: dict) -> str:
        allowed = {"turn_revision", "turn_id", "tenant_id", "reality_id", "session_id", "text", "expected_state_generation"}
        if set(turn) - allowed or set(turn) < allowed - {"expected_state_generation"} or turn["turn_revision"] != "controlled-conversation/1": raise ValueError("TURN_DOCUMENT_INVALID")
        if not all(isinstance(turn[name], str) and turn[name] for name in ("turn_id", "tenant_id", "reality_id", "session_id", "text")): raise ValueError("TURN_DOCUMENT_INVALID")
        if (turn["tenant_id"], turn["reality_id"]) != (self.f4.data["tenant_id"], self.f4.data["reality_id"]): raise ValueError("REALITY_OR_TENANT_ISOLATION")
        expected = turn.get("expected_state_generation")
        if expected is not None and expected != self.f4.data["active_state"]: raise ValueError("STATE_COMPARE_AND_SWAP_FAILED")
        source_hash = hashlib.sha256(turn["text"].encode()).hexdigest(); prior = self.data["turns"].get(turn["turn_id"])
        if prior is not None:
            if prior["source_hash"] != source_hash: raise ValueError("TURN_ID_REUSE_CONFLICT")
            return source_hash
        return source_hash

    def turn(self, turn: dict) -> dict:
        source_hash = self._validate_turn(turn)
        if turn["turn_id"] in self.data["turns"]: return deepcopy(self.data["turns"][turn["turn_id"]]["result"])
        before = self.f4.data["active_state"]
        try: parsed = parse(turn["text"])
        except ValueError as exc:
            result = self._simple(turn, "quarantine" if str(exc) != "CONTROLLED_GRAMMAR_REQUIRED" else "clarification_required", message=str(exc))
            return self._record(turn, source_hash, result, before)
        if parsed.intent in {"confirm", "cancel"}: result = self.confirm(parsed.token, turn) if parsed.intent == "confirm" else self.cancel(parsed.token, turn)
        elif parsed.intent == "select": result = self.select(parsed.token, parsed.choice, turn)
        elif parsed.intent in {"identity", "reality", "capabilities"}: result = self._introspection(turn, parsed.intent)
        elif parsed.intent.startswith("query"): result = self._query(turn, parsed)
        elif parsed.intent == "clear":
            info = self.f4.clear_session(turn["session_id"], "controlled user clear"); self._deactivate_session(turn["session_id"]); self.data["styles"].pop(turn["session_id"], None); result = self._simple(turn, "committed", tier="secondary", **info)
        elif parsed.intent == "preference": result = self._preference(turn, parsed)
        else: result = self._mutation(turn, parsed)
        return self._record(turn, source_hash, result, before)

    def _record(self, turn, source_hash, result, before):
        result["semantic_state_before"] = before; result["semantic_state_after"] = self.f4.data["active_state"]
        self.data["turns"][turn["turn_id"]] = {"source_hash": source_hash, "result": result}; self.data["events"].append({"turn_id": turn["turn_id"], "source_hash": source_hash, "disposition": result["disposition"], "before": before, "after": self.f4.data["active_state"]}); self._write(); return deepcopy(result)

    def _proposal(self, turn, parsed):
        view = proposal_view(parsed, tenant=turn["tenant_id"], reality=turn["reality_id"]); profile = self.f4._profile()
        proposal = {"proposal_revision": "adapter-proposal/1", "turn_id": turn["turn_id"], **view, "session_id": turn["session_id"], "root_generation": profile.root_hash, "compiler_contract_hash": profile.compiler_contract_hash, "state_generation": self.f4.data["active_state"], "source_hash": hashlib.sha256(turn["text"].encode()).hexdigest()}
        proposal["proposal_id"] = digest(proposal); return proposal

    def _new_document(self, turn, parsed, proposal):
        source_id = digest(("f5-source/1", turn["tenant_id"], turn["reality_id"], turn["session_id"] if parsed.tier == "secondary" else "weight", turn["turn_id"])); unit_id = digest(("f5-unit/1", proposal["proposal_id"]))[:24]
        claims = proposal["claims"]
        if parsed.intent == "put_fact": operation = {"operation_id": "put:" + unit_id, "op": "put", "source_unit_id": unit_id, "kind": "fact", "atom": claims[0]["atom_id"], "polarity": parsed.polarity, "authority": 1.0}
        else: operation = {"operation_id": "put:" + unit_id, "op": "put", "source_unit_id": unit_id, "kind": "rule", "inputs": [row["atom_id"] for row in claims[:-1]], "outcome": claims[-1]["atom_id"], "polarity": parsed.polarity, "authority": 1.0}
        doc = self._document(turn, parsed.tier, source_id, turn["turn_id"], None, [operation])
        return doc, {"public_occurrence_id": digest((source_id, unit_id))[:16], "source_id": source_id, "source_unit_id": unit_id, "revision": turn["turn_id"], "tier": parsed.tier, "session_id": turn["session_id"] if parsed.tier == "secondary" else None, "label": claims[-1]["label"], "atom_id": claims[-1]["atom_id"], "kind": "rule" if parsed.intent == "put_rule" else "fact", "active": True, "turn_id": turn["turn_id"]}

    def _document(self, turn, tier, source_id, revision, parent, operations):
        return {"document_revision": "reality-source/1", "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "tier": tier, "session_id": turn["session_id"] if tier == "secondary" else None, "source_id": source_id, "source_revision": revision, "parent_revision": parent, "source_text": turn["text"], "mode": "patch", "operations": operations}

    def _targets(self, turn, parsed):
        label = parsed.claims[0][0]
        return [row for row in self.data["occurrences"].values() if row["active"] and row["label"] == label and row["tier"] == parsed.tier and (parsed.tier != "secondary" or row["session_id"] == turn["session_id"])]

    def _mutation(self, turn, parsed):
        proposal = self._proposal(turn, parsed); occurrences = []
        if parsed.intent in {"correct", "retract"}:
            targets = self._targets(turn, parsed)
            if len(targets) != 1: return self._clarification(turn, proposal, targets)
            target = targets[0]; operations = [{"operation_id": "retract:" + target["source_unit_id"], "op": "retract", "target_unit_id": target["source_unit_id"], "reason": "controlled conversational change"}]
            if parsed.intent == "correct":
                claim = proposal["claims"][1]; new_id = digest(("f5-unit/1", proposal["proposal_id"]))[:24]; operations.append({"operation_id": "put:" + new_id, "op": "put", "source_unit_id": new_id, "kind": "fact", "atom": claim["atom_id"], "polarity": parsed.polarity, "authority": 1.0})
                occurrences.append({**target, "public_occurrence_id": digest((target["source_id"], new_id))[:16], "source_unit_id": new_id, "revision": turn["turn_id"], "label": claim["label"], "atom_id": claim["atom_id"], "active": True, "turn_id": turn["turn_id"]})
            doc = self._document(turn, parsed.tier, target["source_id"], turn["turn_id"], target["revision"], operations); targets_to_close = [target["public_occurrence_id"]]
        else:
            doc, occurrence = self._new_document(turn, parsed, proposal); occurrences = [occurrence]; targets_to_close = []
        compile_document(self.f4._profile(), doc, tenant=turn["tenant_id"], reality=turn["reality_id"])
        payload = {"proposal": proposal, "document": doc, "occurrences": occurrences, "targets_to_close": targets_to_close}
        if parsed.tier == "weight": return self._preview(turn, payload)
        info = self.f4.apply(doc); self._apply_occurrences(payload); return self._simple(turn, "committed", tier="secondary", proposal=proposal, document_hash=semantic_document_hash(doc), **info)

    def _preference(self, turn, parsed):
        proposal = self._proposal(turn, parsed); source_id = digest(("f5-source/1", turn["tenant_id"], turn["reality_id"], turn["session_id"], turn["turn_id"])); unit_id = digest(("preference", proposal["proposal_id"]))[:24]
        operation = {"operation_id": "put:" + unit_id, "op": "put", "source_unit_id": unit_id, "kind": "response_preference", "atom": "f5:preference:style:" + parsed.style, "polarity": "positive", "authority": 1.0}; doc = self._document(turn, "secondary", source_id, turn["turn_id"], None, [operation]); compile_document(self.f4._profile(), doc, tenant=turn["tenant_id"], reality=turn["reality_id"]); info = self.f4.apply(doc); self.data["styles"][turn["session_id"]] = parsed.style
        return self._simple(turn, "committed", tier="secondary", proposal=proposal, document_hash=semantic_document_hash(doc), **info)

    def _preview(self, turn, payload):
        token = digest(("f5-confirmation/1", turn["tenant_id"], turn["reality_id"], turn["session_id"], payload["proposal"]["proposal_id"], self.f4.data["active_root"], self.f4._profile().compiler_contract_hash, self.f4.data["active_state"])); self.data["pending"][token] = {"status": "pending", "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "state_generation": self.f4.data["active_state"], **payload}
        return self._simple(turn, "preview", confirmation_token=token, proposal=payload["proposal"], document_hash=semantic_document_hash(payload["document"]), operator=self.f4._profile().tier("weight").operator)

    def confirm(self, token, turn):
        pending = self.data["pending"].get(str(token))
        if not pending or pending["status"] != "pending": raise ValueError("CONFIRMATION_TOKEN_INVALID")
        if (pending["tenant_id"], pending["reality_id"], pending["session_id"]) != (turn["tenant_id"], turn["reality_id"], turn["session_id"]): raise ValueError("CONFIRMATION_SCOPE_INVALID")
        if pending["state_generation"] != self.f4.data["active_state"]: raise ValueError("CONFIRMATION_STALE")
        compile_document(self.f4._profile(), pending["document"], tenant=turn["tenant_id"], reality=turn["reality_id"]); info = self.f4.apply(pending["document"]); self._apply_occurrences(pending); pending["status"] = "used"
        return self._simple(turn, "committed", tier="weight", confirmation_token=token, **info)

    def cancel(self, token, turn):
        pending = self.data["pending"].get(str(token))
        if not pending or pending["status"] != "pending": raise ValueError("CONFIRMATION_TOKEN_INVALID")
        if pending["session_id"] != turn["session_id"]: raise ValueError("CONFIRMATION_SCOPE_INVALID")
        pending["status"] = "cancelled"; return self._simple(turn, "cancelled", message="The pending Weight change was cancelled. No active state was changed.")

    def _clarification(self, turn, proposal, targets):
        public = [{key: row[key] for key in ("public_occurrence_id", "label", "tier", "session_id", "turn_id")} for row in targets]; token = digest(("f5-continuation/1", proposal["proposal_id"], self.f4.data["active_state"], tuple(row["public_occurrence_id"] for row in public)))
        self.data["continuations"][token] = {"status": "pending", "turn": turn, "proposal": proposal, "state_generation": self.f4.data["active_state"], "candidate_ids": [row["public_occurrence_id"] for row in public]}
        return self._simple(turn, "clarification_required", proposal=proposal, candidate_occurrences=public, continuation_token=token)

    def select(self, token, choice, turn):
        row = self.data["continuations"].get(str(token))
        if not row or row["status"] != "pending" or row["state_generation"] != self.f4.data["active_state"]: raise ValueError("CONTINUATION_STALE_OR_INVALID")
        original = row["turn"]
        if (original["tenant_id"], original["reality_id"], original["session_id"]) != (turn["tenant_id"], turn["reality_id"], turn["session_id"]): raise ValueError("CONTINUATION_SCOPE_INVALID")
        if choice not in row["candidate_ids"]: raise ValueError("CONTINUATION_CHOICE_INVALID")
        target = self.data["occurrences"].get(choice)
        if target is None or not target["active"]: raise ValueError("CONTINUATION_STALE_OR_INVALID")
        proposal = row["proposal"]
        operations = [{"operation_id": "retract:" + target["source_unit_id"], "op": "retract", "target_unit_id": target["source_unit_id"], "reason": "controlled conversational clarification"}]
        occurrences = []
        if proposal["intent"] == "correct":
            claim = proposal["claims"][1]; new_id = digest(("f5-unit/1", proposal["proposal_id"], choice))[:24]
            operations.append({"operation_id": "put:" + new_id, "op": "put", "source_unit_id": new_id, "kind": "fact", "atom": claim["atom_id"], "polarity": proposal["polarity"], "authority": 1.0})
            occurrences.append({**target, "public_occurrence_id": digest((target["source_id"], new_id))[:16], "source_unit_id": new_id, "revision": turn["turn_id"], "label": claim["label"], "atom_id": claim["atom_id"], "active": True, "turn_id": turn["turn_id"]})
        source_turn = {**turn, "text": original["text"]}
        doc = self._document(source_turn, proposal["tier"], target["source_id"], turn["turn_id"], target["revision"], operations)
        compile_document(self.f4._profile(), doc, tenant=turn["tenant_id"], reality=turn["reality_id"])
        payload = {"proposal": proposal, "document": doc, "occurrences": occurrences, "targets_to_close": [choice]}
        row["status"] = "used"
        if proposal["tier"] == "weight": return self._preview(turn, payload)
        info = self.f4.apply(doc); self._apply_occurrences(payload)
        return self._simple(turn, "committed", tier="secondary", proposal=proposal, selected_occurrence_id=choice, document_hash=semantic_document_hash(doc), **info)

    def _apply_occurrences(self, payload):
        for occurrence_id in payload.get("targets_to_close", ()): self.data["occurrences"][occurrence_id]["active"] = False
        for row in payload.get("occurrences", ()): self.data["occurrences"][row["public_occurrence_id"]] = row; self.data["labels"][row["atom_id"]] = row["label"]

    def _deactivate_session(self, session):
        for row in self.data["occurrences"].values():
            if row["tier"] == "secondary" and row["session_id"] == session: row["active"] = False

    def _query(self, turn, parsed):
        label = parsed.claims[0][0]; target = atom_id(turn["tenant_id"], turn["reality_id"], label); query = {"query_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "target": target}; before = self.f4.data["active_state"]; output = self.f4.ask(query)
        if before != self.f4.data["active_state"]: raise ValueError("QUERY_MUTATED_SEMANTIC_STATE")
        states = {row[0]: (row[1], row[2]) for row in output["states"]}; positive, negative = states.get(target, (0.0, 0.0)); selected = output["selected"]
        bundle = {"bundle_revision": "authorized-result/1", "request_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "root_generation": self.f4.data["active_root"], "state_generation": before, "disposition": output["disposition"], "label": label, "atom_id": target, "polarity": None if selected is None else "positive" if selected == 1 else "negative", "support_score": positive if selected != -1 else negative, "opposition_score": negative if selected != -1 else positive, "tension": output["tension"], "contributors": [row[0] for row in output["contributors"]], "required_disclosures": ["custom_reality", "verification"] + (["material_opposition"] if output["tension"] else []), "verification_certificate": output["certificate_hash"], "coverage_certificate": "bounded-structured"}; bundle["authorization_hash"] = digest(bundle)
        text, realization_hash = render(bundle, self._style(turn["session_id"])); verified = audit(bundle, text)
        if not verified: raise ValueError("REALIZATION_AUDIT_FAILED")
        return {"disposition": output["disposition"], "proposal": self._proposal(turn, parsed), "bundle": bundle, "response_text": text, "realization_hash": realization_hash, "claim_audit": verified, "field_result": output}

    def _introspection(self, turn, intent):
        if not self.f4.verify()["verified"]: raise ValueError("STATE_VERIFICATION_FAILED")
        bundle = {"bundle_revision": "authorized-result/1", "request_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "root_generation": self.f4.data["active_root"], "state_generation": self.f4.data["active_state"], "disposition": intent, "identity": self._identity(), "required_disclosures": ["custom_reality"], "verification_certificate": self.f4.verify()["state_hash"]}; bundle["authorization_hash"] = digest(bundle); text, realization_hash = render(bundle, self._style(turn["session_id"])); return {"disposition": intent, "bundle": bundle, "response_text": text, "realization_hash": realization_hash, "claim_audit": audit(bundle, text)}

    def _simple(self, turn, disposition, **extra):
        bundle = {"bundle_revision": "authorized-result/1", "request_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "root_generation": self.f4.data.get("active_root"), "state_generation": self.f4.data.get("active_state"), "disposition": disposition, **extra}; bundle["authorization_hash"] = digest(bundle); text, realization_hash = render(bundle, self._style(turn["session_id"]) if self.f4.data["active_primary"] else "brief"); return {"disposition": disposition, **extra, "bundle": bundle, "response_text": text, "realization_hash": realization_hash, "claim_audit": audit(bundle, text)}

    def inspect(self, session: str | None = None): return {"adapter_revision": self.data["revision"], "f4": self.f4.inspect(session), "active_occurrences": [row for row in self.data["occurrences"].values() if row["active"] and (row["tier"] == "weight" or session is None or row["session_id"] == session)], "pending": {token: row["status"] for token, row in self.data["pending"].items()}, "styles": self.data["styles"], "turn_count": len(self.data["turns"]), "ledger_hash": digest({key: value for key, value in self.data.items() if key != "turns"})}

    def explain(self, turn_id: str):
        if turn_id not in self.data["turns"]: raise ValueError("TURN_UNKNOWN")
        return deepcopy(self.data["turns"][turn_id])

    def activate_state(self, generation: str): self.f4.activate_state(generation); self._write()

    def verify(self):
        f4 = self.f4.verify(); ok = f4["verified"] and self.data.get("revision") == "controlled-conversation/1"
        for turn_id, row in self.data.get("turns", {}).items(): ok = ok and isinstance(turn_id, str) and len(row.get("source_hash", "")) == 64
        return {"verified": bool(ok), "f4": f4, "ledger_hash": digest(self.data), "active_state": self.f4.data.get("active_state")}
