"""Persistent F6 natural adapter over the qualified F5/F4 stack."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata

from ltm_r2.codec import digest
from ltm_four_level_f5.runtime import ConversationalRuntime
from .templates import root_template, primary_source

from .candidates import propose
from .gate import gate, DEFAULTS
from .model import QwenBridge, ModelUnavailable, default_snapshot, manifest
from .projection import project
from .realization import realize
from .references import eligible, resolve
from .schemas import validate_turn
from .transactions import stage, publish


def _atomic(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(".tmp"); candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)); candidate.replace(path)


class NaturalRuntime:
    def __init__(self, workspace: str | Path, bridge=None, snapshot: str | Path | None = None):
        self.workspace = Path(workspace); self.f5_path = self.workspace / "f5"; self.state_path = self.workspace / "f6.json"; self.bridge = bridge; self.snapshot = Path(snapshot) if snapshot else default_snapshot()
        self.data = json.loads(self.state_path.read_text()) if self.state_path.exists() else {"revision": "natural-conversation/1", "tenant_id": None, "reality_id": None, "active_generation": None, "generations": {}, "turns": {}, "occurrences": {}, "events": [], "controls": dict(DEFAULTS), "model_manifest": None, "neural_responses": 0, "fallback_responses": 0}
        self.f5 = ConversationalRuntime(self.f5_path)

    def _write(self): _atomic(self.state_path, self.data)
    def _bridge(self):
        if self.bridge is None: self.bridge = QwenBridge(self.snapshot)
        return self.bridge

    def init(self, root=None, primary=None, *, verify_weights=False):
        self.workspace.mkdir(parents=True, exist_ok=True)
        if self.data["active_generation"] is not None: raise ValueError("ALREADY_INITIALIZED")
        root = root or root_template(); primary = primary or primary_source(); info = self.f5.init(root, primary); model_info = manifest(self.snapshot, hash_weights=verify_weights)
        self.data.update(tenant_id=root["tenant_id"], reality_id=root["reality_id"], model_manifest=model_info, controls={"confidence": max(0.9, float(root["optimizer"]["candidate_threshold"])), "margin": max(0.1, float(root["optimizer"]["alternative_margin"])), "reference_margin": max(0.15, float(root["optimizer"]["alternative_margin"])), "maximum_actions": min(3, int(root["resource_limits"]["maximum_operations"])), "maximum_input_chars": min(4096, int(root["resource_limits"]["maximum_units"]))}); self._publish_generation(None, "init"); return {**info, "f6_generation": self.data["active_generation"], "model_manifest_hash": model_info["manifest_hash"]}

    def _identity(self): return self.f5._identity()
    def _f5_turn(self, runtime, outer, text, suffix):
        return runtime.turn({"turn_revision": "controlled-conversation/1", "turn_id": f'f6:{outer["turn_id"]}:{suffix}', "tenant_id": outer["tenant_id"], "reality_id": outer["reality_id"], "session_id": outer["session_id"], "text": text})

    def _validate(self, turn):
        validate_turn(turn)
        if (turn["tenant_id"], turn["reality_id"]) != (self.data["tenant_id"], self.data["reality_id"]): raise ValueError("TENANT_OR_REALITY_ISOLATION")
        if turn.get("expected_generation") not in {None, self.data["active_generation"]}: raise ValueError("F6_COMPARE_AND_SWAP_FAILED")
        if unicodedata.normalize("NFC", turn["text"]) != turn["text"]: raise ValueError("TURN_NOT_NFC")
        source_hash = hashlib.sha256(turn["text"].encode()).hexdigest(); prior = self.data["turns"].get(turn["turn_id"])
        if prior and prior["source_hash"] != source_hash: raise ValueError("TURN_ID_REUSE_CONFLICT")
        return source_hash, prior

    def turn(self, turn: dict) -> dict:
        source_hash, prior = self._validate(turn)
        if prior: return deepcopy(prior["result"])
        before = self.data["active_generation"]
        if turn.get("mode") == "controlled":
            result = self._f5_turn(self.f5, turn, turn["text"], "controlled"); output = self._wrap_f5(turn, result, None, [], "controlled")
        else:
            try: proposal = propose(turn, self._bridge()); disposition, proposal, failures = gate(proposal, turn["text"], self.data["controls"])
            except ModelUnavailable as error: output = self._simple(turn, "controlled_fallback", str(error), natural_available=False); return self._record(turn, source_hash, output, before)
            except ValueError as error: output = self._simple(turn, "quarantine", str(error)); return self._record(turn, source_hash, output, before)
            if disposition != "accepted": output = self._simple(turn, disposition, ",".join(failures), proposal=proposal.as_dict())
            else: output = self._execute(turn, proposal)
        return self._record(turn, source_hash, output, before)

    def _execute(self, turn, proposal):
        if all(action.operation == "none" for action in proposal.actions):
            return self._wrap_f5(turn, {"disposition": proposal.actions[-1].act}, proposal.as_dict(), [], proposal.actions[-1].act)
        staged_path = self.workspace / (".stage-" + turn["turn_id"].replace("/", "_")); stage(self.f5_path, staged_path); runtime = ConversationalRuntime(staged_path); projections = []; results = []; additions = []; closes = []
        candidates = eligible(self.data["occurrences"], turn["tenant_id"], turn["reality_id"], turn["session_id"])
        try:
            for action in proposal.actions:
                clause = " ".join(span.text(turn["text"]) for span in action.spans) or turn["text"]; resolution = resolve(clause, candidates); state, ids, margin = resolution
                if action.operation in {"query", "correct", "retract"} and state == "ambiguous": raise ValueError("REFERENCE_AMBIGUOUS")
                projection = project(action, turn["text"], turn, self.data["occurrences"], candidates, resolution); projections.append(projection["certificate"])
                if action.operation == "confirm":
                    pending = [token for token, status in runtime.inspect(turn["session_id"])["pending"].items() if status == "pending"]
                    if len(pending) != 1: raise ValueError("CONFIRMATION_REFERENCE_AMBIGUOUS")
                    projection["command"] = "confirm " + pending[0]
                elif action.operation == "cancel":
                    pending = [token for token, status in runtime.inspect(turn["session_id"])["pending"].items() if status == "pending"]
                    if len(pending) != 1: raise ValueError("CONFIRMATION_REFERENCE_AMBIGUOUS")
                    projection["command"] = "cancel " + pending[0]
                if projection["command"]:
                    result = self._f5_turn(runtime, turn, projection["command"], action.action_id); results.append(result)
                    if result["disposition"] in {"clarification_required", "quarantine"}: raise ValueError("F5_PROJECTION_REJECTED")
                else: result = {"disposition": action.act}
                if action.operation in {"put_fact", "put_rule"} and projection["proposition_id"]:
                    occurrence_id = digest(("f6-occurrence/1", turn["turn_id"], action.action_id)); additions.append({"occurrence_id": occurrence_id, "proposition_id": projection["proposition_id"], "label": projection["display_label"], "tier": action.scope, "session_id": turn["session_id"] if action.scope == "secondary" else None, "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "active": result.get("disposition") != "preview", "recency": len(self.data["events"]) + len(additions) + 1})
                if action.operation in {"correct", "retract"} and projection["target"]: closes.append(projection["target"]["occurrence_id"])
                if action.operation == "confirm" and result.get("disposition") == "committed":
                    for row in self.data["occurrences"].values():
                        if row["tier"] == "weight" and not row["active"]: row["active"] = True
            if not runtime.verify()["verified"]: raise ValueError("STAGED_F5_VERIFICATION_FAILED")
        except Exception as error:
            shutil.rmtree(staged_path, ignore_errors=True); return self._simple(turn, "clarification_required" if "AMBIGUOUS" in str(error) else "quarantine", str(error), proposal=proposal.as_dict(), projections=projections)
        old = self.data["active_generation"]; archive = self.workspace / "generations" / old / "f5"; publish(self.f5_path, staged_path, archive); self.f5 = ConversationalRuntime(self.f5_path)
        for occurrence_id in closes:
            if occurrence_id in self.data["occurrences"]: self.data["occurrences"][occurrence_id]["active"] = False
        for row in additions: self.data["occurrences"][row["occurrence_id"]] = row
        self._publish_generation(old, turn["turn_id"]); final = results[-1] if results else {"disposition": proposal.actions[-1].act}; return self._wrap_f5(turn, final, proposal.as_dict(), projections, proposal.actions[-1].act)

    def _wrap_f5(self, turn, result, proposal, projections, natural_act):
        disposition = result.get("disposition", natural_act)
        if natural_act in {"greeting", "farewell", "thanks", "wellbeing", "uncertain", "help"}: disposition = natural_act
        bundle = {"bundle_revision": "natural-authorized-result/1", "turn_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "f6_generation": self.data["active_generation"], "f5_state_generation": self.f5.f4.data["active_state"], "disposition": disposition, "identity": self._identity(), "required_disclosures": [] if disposition in {"greeting", "thanks", "wellbeing", "farewell", "capabilities", "help", "uncertain"} else ["custom_reality"]}
        if result.get("bundle"):
            inner = result["bundle"]; opaque = inner.get("label"); occurrence = next((row for row in self.data["occurrences"].values() if opaque == "f6:" + row["proposition_id"]), None); bundle.update(label=occurrence["label"] if occurrence else opaque, polarity=inner.get("polarity"), support_score=inner.get("support_score"), opposition_score=inner.get("opposition_score"), tension=inner.get("tension"))
            if disposition in {"candidate", "alternatives"}: bundle["required_disclosures"].append("verification")
            if disposition == "alternatives": bundle["required_disclosures"].append("material_opposition")
        bundle["authorization_hash"] = digest(bundle); text, template, neural, renderer_certificate = realize(bundle, self._bridge()); self.data["neural_responses" if neural else "fallback_responses"] += 1
        return {"disposition": disposition, "proposal": proposal, "projections": projections, "f5_result": result, "bundle": bundle, "response_text": text, "template_id": template, "neural_response_accepted": neural, "renderer_certificate": renderer_certificate}

    def _simple(self, turn, disposition, reason, **extra):
        bundle = {"bundle_revision": "natural-authorized-result/1", "turn_id": turn["turn_id"], "tenant_id": turn["tenant_id"], "reality_id": turn["reality_id"], "session_id": turn["session_id"], "f6_generation": self.data["active_generation"], "f5_state_generation": self.f5.f4.data.get("active_state"), "disposition": disposition if disposition in {"clarification_required", "quarantine"} else "quarantine", "required_disclosures": [], "authorization_hash": digest((turn["turn_id"], disposition, reason))}; text, template, neural, certificate = realize(bundle, self.bridge or __import__("ltm_four_level_f6.model", fromlist=["ReplayBridge"]).ReplayBridge(lambda _: "unsupported")); return {"disposition": disposition, "reason": reason, "response_text": text, "template_id": template, "neural_response_accepted": neural, "bundle": bundle, **extra}

    def _record(self, turn, source_hash, result, before):
        result["generation_before"] = before; result["generation_after"] = self.data["active_generation"]; self.data["turns"][turn["turn_id"]] = {"source_hash": source_hash, "turn": turn, "result": result}; self.data["events"].append({"turn_id": turn["turn_id"], "session_id": turn["session_id"], "disposition": result["disposition"], "generation": self.data["active_generation"]}); self._write(); return deepcopy(result)

    def _publish_generation(self, parent, event):
        generation = digest(("f6-generation/1", parent, self.f5.f4.data["active_state"], digest(self.data["occurrences"]), event)); self.data["generations"][generation] = {"parent": parent, "f5_state": self.f5.f4.data["active_state"], "event": event}; self.data["active_generation"] = generation; self._write()
        snapshot = self.workspace / "generations" / generation / "f5"
        if not snapshot.exists(): snapshot.parent.mkdir(parents=True, exist_ok=True); shutil.copytree(self.f5_path, snapshot)

    def activate_generation(self, generation):
        if generation not in self.data["generations"]: raise ValueError("F6_GENERATION_UNKNOWN")
        source = self.workspace / "generations" / generation / "f5"
        if not source.exists(): raise ValueError("F6_GENERATION_NOT_REPLAYABLE")
        staged = self.workspace / ".activate"; stage(source, staged); current = self.data["active_generation"]; publish(self.f5_path, staged, self.workspace / "generations" / current / "f5"); self.f5 = ConversationalRuntime(self.f5_path); self.data["active_generation"] = generation; self._write()

    def inspect(self, session=None):
        total = self.data["neural_responses"] + self.data["fallback_responses"]; return {"f6_generation": self.data["active_generation"], "model_manifest": self.data["model_manifest"], "model_device": getattr(self.bridge, "device", "unloaded"), "identity": self._identity() if self.f5.f4.data["active_primary"] else None, "f5": self.f5.inspect(session), "active_occurrences": eligible(self.data["occurrences"], self.data["tenant_id"], self.data["reality_id"], session) if session else [row for row in self.data["occurrences"].values() if row["active"]], "neural_response_acceptance": self.data["neural_responses"] / max(1, total), "ledger_hash": digest({key: value for key, value in self.data.items() if key != "turns"})}
    def explain(self, turn_id):
        if turn_id not in self.data["turns"]: raise ValueError("TURN_UNKNOWN")
        return deepcopy(self.data["turns"][turn_id])
    def verify(self):
        ok = self.data.get("revision") == "natural-conversation/1" and self.data.get("active_generation") in self.data.get("generations", {}) and self.f5.verify()["verified"]
        return {"verified": bool(ok), "f6_generation": self.data.get("active_generation"), "f5": self.f5.verify(), "ledger_hash": digest(self.data)}
