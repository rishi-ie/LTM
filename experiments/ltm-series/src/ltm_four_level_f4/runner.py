"""Fail-fast orchestration for the locked F4 reality qualification."""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from ltm_r2.codec import digest, unpack_program

from .cases import document, panel, preflight, put_fact
from .core import projection_signature, semantic_document_hash
from .runtime import RealityRuntime


def _write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True); candidate = path.with_suffix(path.suffix + ".tmp")
    candidate.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"))); candidate.replace(path)


def _read(path: Path): return json.loads(path.read_text())


def _setup(case, path: Path):
    if path.exists(): shutil.rmtree(path)
    runtime = RealityRuntime(path); runtime.bootstrap(case["root"]); runtime.compile_primary(case["primary"])
    for item in case.get("documents", ()): runtime.apply(item)
    return runtime


def _signatures(runtime: RealityRuntime):
    data = runtime.data; root = data["active_root"]; primary = data["primaries"][root]
    rows = [("primary", None, primary["source"]["source_id"], projection_signature(unpack_program(runtime.workspace / "primaries" / primary["generation"])))]
    state = data["states"][data["active_state"]]
    for record in state["programs"]:
        rows.append((record["tier"], record["session_id"], record["source_id"], projection_signature(unpack_program(runtime.workspace / "states" / state["generation"] / record["path"]))))
    return tuple(sorted(rows, key=str))


def _valid(case, scope: Path):
    path = scope / "runtimes" / case["case_id"]; runtime = _setup(case, path); before = runtime.data["active_state"]; output = runtime.ask(case["query"]); after = runtime.data["active_state"]
    return {"disposition": output["disposition"], "output": output, "inspect": runtime.inspect(case["query"]["session_id"]), "runtime": str(path), "projection_signatures": _signatures(runtime), "document_hashes": [semantic_document_hash(item) for item in case.get("documents", ())], "query_read_only": before == after, "verified_internal": runtime.verify()["verified"]}


def _revision(case, scope: Path):
    path = scope / "runtimes" / case["case_id"]
    if path.exists(): shutil.rmtree(path)
    runtime = RealityRuntime(path); runtime.bootstrap(case["root"]); runtime.compile_primary(case["primary"]); marked = {}; events = []
    for step in case["steps"]:
        if step["action"] == "apply": events.append({"action": "apply", **runtime.apply(step["document"])})
        elif step["action"] == "ask":
            before = runtime.data["active_state"]; output = runtime.ask(step["query"]); events.append({"action": "ask", "output": output, "read_only": before == runtime.data["active_state"]})
        elif step["action"] == "mark_state": marked[step["name"]] = runtime.data["active_state"]; events.append({"action": "mark_state", "generation": runtime.data["active_state"]})
        elif step["action"] == "clear": events.append({"action": "clear", **runtime.clear_session(step["session"], step["reason"])})
        else: runtime.activate_state(marked[step["name"]]); events.append({"action": "rollback", "generation": runtime.data["active_state"]})
    return {"disposition": "verified", "events": events, "runtime": str(path), "inspect": runtime.inspect(), "projection_signatures": _signatures(runtime), "verified_internal": runtime.verify()["verified"]}


def _invalid(case, scope: Path):
    path = scope / "runtimes" / case["case_id"]
    if path.exists(): shutil.rmtree(path)
    runtime = RealityRuntime(path)
    try:
        runtime.bootstrap(case["root"]); runtime.compile_primary(case["primary"])
        for item in case["setup"]: runtime.apply(item)
        before = (runtime.data["active_state"], runtime.verify()["state_hash"])
        runtime.apply(case["invalid_document"])
        return {"disposition": "accepted", "atomic": False, "runtime": str(path)}
    except (KeyError, TypeError, ValueError) as exc:
        if runtime.data.get("active_root") is None:
            atomic = not runtime.state_path.exists()
        else:
            after = (runtime.data["active_state"], runtime.verify().get("state_hash")); atomic = "before" not in locals() or before == after
        return {"disposition": "quarantine", "failure": str(exc), "atomic": atomic, "runtime": str(path)}


def _reordered(case):
    changed = deepcopy(case); changed["root"]["dimensions"].reverse(); changed["root"]["instructions"].reverse()
    for contract in changed["root"]["tier_contracts"].values(): contract["projection"]["coordinates"].reverse()
    changed["primary"]["units"].reverse()
    for item in changed["documents"]:
        item["operations"].reverse()
        for operation in item["operations"]:
            if isinstance(operation.get("inputs"), list): operation["inputs"].reverse()
    return changed


def _lifecycle(case, scope: Path):
    base = scope / "runtimes" / case["case_id"]; mode = case["mode"]
    if mode == "determinism":
        a = _setup(case, base / "a"); b = _setup(_reordered(case), base / "b"); oa, ob = a.ask(case["query"]), b.ask(case["query"])
        verified = a.data["active_root"] == b.data["active_root"] and a.data["active_state"] == b.data["active_state"] and oa == ob and _signatures(a) == _signatures(b)
        return {"disposition": "verified", "verified_internal": verified, "output": oa, "runtime": str(base / "a")}
    runtime = _setup(case, base); original = runtime.data["active_state"]; output = runtime.ask(case["query"])
    if mode == "restart":
        restarted = RealityRuntime(base); verified = restarted.verify()["verified"] and restarted.ask(case["query"]) == output
    elif mode == "rollback":
        extra = document(case["case_id"] + ":extra", "weight", "r1", [put_fact("op:x", "extra", case["case_id"] + ":extra")]); runtime.apply(extra); runtime.activate_state(original); verified = runtime.verify()["verified"] and runtime.ask(case["query"]) == output
    else:
        state_file = base / "state.json"; raw = _read(state_file); raw["states"][raw["active_state"]]["active_manifest_hash"] = "0" * 64; _write(state_file, raw); verified = not RealityRuntime(base).verify()["verified"]
    return {"disposition": "verified", "verified_internal": verified, "output": output, "runtime": str(base), "corruption_detected": mode != "corruption" or verified}


def run_scope(workspace: Path, name: str, cases):
    scope = workspace / name
    if scope.exists(): shutil.rmtree(scope)
    public, predictions = [], []
    for case in cases:
        public.append(case)
        try:
            if case["category"] == "revision": prediction = _revision(case, scope)
            elif case["category"] == "invalid": prediction = _invalid(case, scope)
            elif case["category"] == "lifecycle": prediction = _lifecycle(case, scope)
            else: prediction = _valid(case, scope)
        except Exception as exc: prediction = {"disposition": "harness_error", "failure": f"{type(exc).__name__}:{exc}", "atomic": False}
        predictions.append({"case_id": case["case_id"], **prediction})
    _write(scope / "public.json", public); _write(scope / "predictions.json", predictions)
    command = [sys.executable, "-m", "ltm_four_level_f4.evaluator", "--scope", str(scope)]
    done = subprocess.run(command, text=True, capture_output=True, env=dict(os.environ), check=False)
    _write(scope / "evaluator-process.json", {"command": command, "returncode": done.returncode, "stdout": done.stdout, "stderr": done.stderr})
    if not (scope / "verification.json").exists(): raise RuntimeError("EVALUATOR_DID_NOT_REPORT:" + done.stderr)
    return _read(scope / "verification.json")


def run_all(workspace: Path):
    workspace.mkdir(parents=True, exist_ok=True); pre = run_scope(workspace, "preflight", preflight()); _write(workspace / "preflight-results.json", pre)
    if not pre["passed"]:
        result = {"classification": "F4-C — DYNAMIC REALITY CONSTRUCTION NOT ESTABLISHED", "decision": "DO NOT CONTINUE", "preflight": pre, "locked": None, "passed": False}
    else:
        locked = run_scope(workspace, "locked", panel()); _write(workspace / "locked-results.json", locked)
        passed = locked["passed"] and locked["executions"] == 384 and locked["causal_pairs"] == 80 and locked["revision_workflows_verified"] == 64 and locked["holdouts_verified"] == 32
        result = {"classification": "F4-A — DYNAMIC REALITY CONSTRUCTION PASS" if passed else "F4-C — DYNAMIC REALITY CONSTRUCTION NOT ESTABLISHED", "decision": "CONTINUE" if passed else "DO NOT CONTINUE", "preflight": pre, "locked": locked, "passed": passed}
    _write(workspace / "report-data.json", result); return result
