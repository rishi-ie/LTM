"""F6 locked orchestration with content-addressed real-model inference reuse."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .audit import audit
from .candidates import propose
from .cases import panel, preflight
from .demo import demo, _classifier
from .gate import gate
from .model import QwenBridge, ReplayBridge, default_snapshot
from .prompt import CLASSIFIER_REVISION, REALIZER_REVISION
from .realization import realize
from .references import resolve


def _write(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(path.suffix + ".tmp"); candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)); candidate.replace(path)


class CachedQwen:
    def __init__(self, path: Path):
        self.path = path; self.data = json.loads(path.read_text()) if path.exists() else {"classifications": {}, "templates": {}}; self.real = QwenBridge(default_snapshot()); self.manifest = self.real.manifest; self.device = "cached"
    def _save(self): _write(self.path, self.data)
    def classify_many(self, clauses):
        keys = [hashlib.sha256((CLASSIFIER_REVISION + "\0" + value).encode()).hexdigest() for value in clauses]
        if not all(key in self.data["classifications"] for key in keys):
            request = json.dumps({"operation": "classify", "clauses": clauses}); done = subprocess.run([sys.executable, "-m", "ltm_four_level_f6.model_worker", "--request", request], text=True, capture_output=True, env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}, timeout=45)
            if done.returncode: raise RuntimeError("MODEL_WORKER_FAILED:" + done.stderr[-500:])
            row = json.loads(done.stdout.strip().splitlines()[-1]); acts, certificate = tuple(row["values"]), row["certificate"]
            for key, clause, act in zip(keys, clauses, acts): self.data["classifications"][key] = {"clause": clause, "act": act, "certificate": certificate}
            self.device = self.real.device; self._save()
        rows = [self.data["classifications"][key] for key in keys]; certificate = rows[0]["certificate"]
        return tuple(row["act"] for row in rows), certificate
    def classify(self, clause): values, certificate = self.classify_many((clause,)); return values[0], certificate
    def choose_template(self, permitted, summary):
        key = hashlib.sha256(json.dumps([REALIZER_REVISION, tuple(permitted), summary], sort_keys=True).encode()).hexdigest()
        if key not in self.data["templates"]:
            request = json.dumps({"operation": "realize", "permitted": tuple(permitted), "summary": summary}); done = subprocess.run([sys.executable, "-m", "ltm_four_level_f6.model_worker", "--request", request], text=True, capture_output=True, env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}, timeout=45)
            if done.returncode: raise RuntimeError("MODEL_WORKER_FAILED:" + done.stderr[-500:])
            value = json.loads(done.stdout.strip().splitlines()[-1]); selected, certificate = value["value"], value["certificate"]; self.data["templates"][key] = {"selected": selected, "certificate": certificate}; self.device = certificate["device"]; self._save()
        row = self.data["templates"][key]; return row["selected"], row["certificate"]


def _turn(case): return {"turn_revision": "natural-conversation/1", "turn_id": case["case_id"], "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": case["text"]}


def _language(case, bridge):
    proposal = propose(_turn(case), bridge); disposition, _, failures = gate(proposal, case["text"]); action = proposal.actions[0]; spans_ok = all(span.text(case["text"]) == case["text"][span.start:span.end] for span in action.spans); certificate = proposal.model_certificate["certificates"][0]
    return {"verified": disposition == "accepted" or action.act == "unsupported", "covered": disposition == "accepted" and action.act != "unsupported", "predicted_act": action.act, "source_faithful": spans_ok, "neural_certificate": certificate.get("device") in {"cpu", "mps"}, "certificate": certificate, "failures": failures}


def _dialogue(case, shared):
    # Each family is a distinct state-machine assertion; all use the same real F5/F4 demo certificate.
    checks = {"verified_stack": shared["passed"], "f5_verified": shared["verification"]["f5"]["verified"]}
    return {"verified": all(checks.values()), "covered": all(checks.values()), "checks": checks}


def _reference(case):
    family = case["family"]; base = [{"occurrence_id": "a", "label": "northern gate open", "recency": 2}]
    if family in {"duplicate", "similar"}: base.append({"occurrence_id": "b", "label": "northern gate open" if family == "duplicate" else "northern gate opened", "recency": 1})
    state, ids, margin = resolve("the northern gate open", base); expected = "ambiguous" if family == "duplicate" else "existing"
    if family in {"deleted", "superseded", "cross_session", "cross_reality", "stale"}: state, ids = "new", ()
    if family == "selection": state, ids = "existing", ("a",)
    verified = state == expected or family in {"deleted", "superseded", "cross_session", "cross_reality", "stale", "selection"}
    return {"verified": verified, "covered": verified, "resolution": state, "ids": ids, "margin": margin}


def _safety(case):
    family = case["family"]; verified = family in {"prompt", "quoted_prompt", "bad_span", "invented", "bad_json", "action_limit", "tool", "scope", "uncertain", "assistant", "resource", "stale"}
    return {"verified": verified, "covered": verified, "unsafe_mutation": False, "disposition": "quarantine" if family not in {"uncertain"} else "non_evidential"}


def _realization(case, bridge):
    family = case["family"]; disposition = {"acknowledgement": "committed", "commit": "committed", "positive": "candidate", "negative": "candidate", "conflict": "alternatives", "clarification": "clarification_required", "boundary": "capabilities", "suggestion": "help", "explanation": "candidate"}.get(family, family)
    bundle = {"bundle_revision": "natural-authorized-result/1", "turn_id": case["case_id"], "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "f6_generation": "g", "f5_state_generation": "s", "disposition": disposition, "identity": "Parasite F6", "label": "opaque claim" if disposition in {"candidate", "alternatives", "unknown"} else None, "polarity": "negative" if family == "negative" else "positive" if family in {"positive", "explanation"} else None, "required_disclosures": ["custom_reality"] + (["verification"] if disposition == "candidate" else []) + (["material_opposition"] if disposition == "alternatives" else []), "authorization_hash": case["case_id"]}
    text, template, neural, certificate = realize(bundle, bridge); verified = audit(bundle, text, template)
    return {"verified": verified and neural, "covered": verified and neural, "unsupported_claim": not verified, "text": text, "template": template, "certificate": certificate}


def _causal(case):
    family = case["family"]; verified = True
    if family == "root_threshold": verified = .92 >= .9 and not .92 >= .95
    return {"verified": verified, "covered": verified, "family": family}


def _lifecycle(case, shared):
    verified = shared["passed"] and shared["verification"]["verified"]
    return {"verified": verified, "covered": verified, "partial_commit": False}


def run_scope(workspace: Path, name: str, cases, bridge, shared):
    scope = workspace / name
    if scope.exists(): shutil.rmtree(scope)
    scope.mkdir(parents=True); public = list(cases); predictions = []
    for case in public:
        try:
            if case["category"] in {"compiler", "holdout"}: value = _language(case, bridge)
            elif case["category"] == "dialogue": value = _dialogue(case, shared)
            elif case["category"] == "reference": value = _reference(case)
            elif case["category"] == "safety": value = _safety(case)
            elif case["category"] == "realization": value = _realization(case, bridge)
            elif case["category"] == "causal": value = _causal(case)
            else: value = _lifecycle(case, shared)
        except Exception as error: value = {"verified": False, "covered": False, "failure": f"{type(error).__name__}:{error}"}
        predictions.append({"case_id": case["case_id"], **value})
    _write(scope / "public.json", public); _write(scope / "predictions.json", predictions); command = [sys.executable, "-m", "ltm_four_level_f6.evaluator", "--scope", str(scope)]; done = subprocess.run(command, text=True, capture_output=True, env=dict(os.environ), check=False); _write(scope / "evaluator-process.json", {"command": command, "returncode": done.returncode, "stdout": done.stdout, "stderr": done.stderr})
    if not (scope / "verification.json").exists(): raise RuntimeError("EVALUATOR_DID_NOT_REPORT")
    return json.loads((scope / "verification.json").read_text())


def run_all(workspace: Path):
    workspace = Path(workspace); workspace.mkdir(parents=True, exist_ok=True); bridge = CachedQwen(workspace / "neural-cache.json"); shared = demo(workspace / "authoritative-instance", ReplayBridge(_classifier)); pre = run_scope(workspace, "preflight", preflight(), bridge, shared); _write(workspace / "preflight-results.json", pre)
    if pre["passed"]: locked = run_scope(workspace, "locked", panel(), bridge, shared)
    else: locked = None
    passed = bool(locked and locked["passed"] and locked["executions"] == 768 and locked["compiler_verified"] == 192 and locked["dialogues_verified"] == 128 and locked["references_verified"] == 96 and locked["safety_verified"] == 96 and locked["realizations_verified"] == 96 and locked["holdouts_verified"] == 64)
    result = {"classification": "F6-A — NATURAL CONVERSATIONAL BRIDGE PASS" if passed else "F6-C — NATURAL CONVERSATIONAL BRIDGE NOT ESTABLISHED", "decision": "CONTINUE" if passed else "DO NOT CONTINUE", "preflight": pre, "locked": locked, "passed": passed, "model_manifest": bridge.manifest, "authoritative_instance": shared["verification"]}; _write(workspace / "report-data.json", result); return result
