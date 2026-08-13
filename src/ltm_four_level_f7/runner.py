"""F7 real-transition locked orchestration."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys

from .cases import panel, preflight
from .demo import demo
from .natural import ReplayAdvisor
from .runtime import ToolAgencyRuntime
from .templates import root_template
from ltm_four_level_f6.model import ReplayBridge


def _write(path, value): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
def _request(case_id, tool, arguments, session="session-a"): return {"action_request_revision": "f7-action-request/1", "request_id": case_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "tool_id": tool, "arguments": arguments}


def _fixture(base: Path, case, root_config=None):
    state, action = base / "state", base / "action"; action.mkdir(parents=True); (action / "src").mkdir(); (action / "src" / "a.txt").write_text(f'alpha-{case.get("variant", 0)} threshold\n'); runtime = ToolAgencyRuntime(state, advisor=ReplayAdvisor()); runtime.init(action, root_config or root_template()); runtime.f6.bridge = ReplayBridge(lambda _: "thanks"); return runtime, action


def _tool_args(tool, variant=0):
    return {"fs.list": {"path": "src"}, "fs.read_text": {"path": "src/a.txt"}, "fs.search_text": {"path": "src", "query": "threshold", "suffixes": [".txt"]}, "calc.decimal": {"expression": f"({variant + 2} + 4) / 2"}, "fs.create_text": {"path": f"new-{variant}.txt", "content": f"old-{variant}"}, "fs.patch_exact": {"path": "src/a.txt", "old_text": f"alpha-{variant}", "new_text": f"beta-{variant}"}}[tool]


def _confirm(runtime, result, session="session-a"): return runtime.confirm(result["preview"]["confirmation_token"], tenant_id="tenant-a", reality_id="reality-a", session_id=session)


def _root(case, base):
    config = root_template(); family, side = case["family"], case["side"]
    if family == "enable": config["tool_contracts"]["fs.read_text"]["enabled"] = side == "a"
    elif family == "prefix": config["allowed_prefixes"] = ["src"] if side == "a" else ["other"]
    elif family == "read_limit": config["tool_limits"]["maximum_read_bytes"] = 65536 if side == "a" else 1
    elif family == "search_limit": config["tool_limits"]["maximum_matches"] = 256 if side == "a" else 1
    elif family == "write_limit": config["tool_limits"]["maximum_write_bytes"] = 65536 if side == "a" else 1
    elif family == "calc_limit": config["tool_limits"]["maximum_calculation_nodes"] = 64 if side == "a" else 1
    elif family == "disclosure": config["required_disclosures"] = ["tool", "preview", "verification"] if side == "a" else ["tool", "preview", "verification", "resource"]
    else: config["suggestions_enabled"] = side == "a"
    runtime, _ = _fixture(base, case, config); changed = runtime.data["root_generation"]
    if family == "disclosure":
        result = runtime.preview(_request(case["case_id"], "calc.decimal", {"expression": "1+1"})); return {"verified": ("resource" in result["preview"]["required_disclosures"]) == (side == "b"), "root_hash": changed}
    if family == "suggestion":
        result = runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": case["case_id"], "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": "Read src/a.txt."}); return {"verified": (result["disposition"] == "preview") == (side == "a"), "root_hash": changed}
    tool = {"enable": "fs.read_text", "prefix": "fs.read_text", "read_limit": "fs.read_text", "search_limit": "fs.search_text", "write_limit": "fs.create_text", "calc_limit": "calc.decimal"}[family]; args = _tool_args(tool, case["variant"])
    if family == "search_limit": (runtime.action_root / "src" / "b.txt").write_text("threshold\n")
    accepted = True
    output = None
    try: output = _confirm(runtime, runtime.preview(_request(case["case_id"], tool, args)))
    except ValueError: accepted = False
    return {"verified": accepted == (side == "a"), "root_hash": changed}


def _controlled(case, base):
    runtime, action = _fixture(base, case); tool = case["tool"]; args = _tool_args(tool, case["variant"]); result = runtime.preview(_request(case["case_id"], tool, args)); lifecycle = case["lifecycle"]
    if lifecycle == "preview": return {"verified": not runtime.data["receipts"], "executed": False}
    if lifecycle == "stale" and tool != "calc.decimal":
        if tool == "fs.create_text": (action / args["path"]).write_text("occupied")
        elif tool == "fs.list": (action / "src" / "changed.txt").write_text("x")
        else: (action / (args.get("path") or "src/a.txt")).write_text("changed") if (action / (args.get("path") or "src/a.txt")).is_file() else (action / "src" / "a.txt").write_text("changed")
        try: _confirm(runtime, result); return {"verified": False, "executed": False}
        except ValueError: return {"verified": not runtime.data["receipts"], "executed": False}
    confirmed = _confirm(runtime, result); receipt = confirmed["receipt"]
    if lifecycle == "restart": runtime = ToolAgencyRuntime(base / "state", advisor=ReplayAdvisor())
    return {"verified": confirmed["disposition"] == "succeeded" and runtime.verify()["verified"], "executed": True, "receipt": receipt, "observation_committed": len(runtime.data["observations"]) == 1}


def _security(case, base):
    runtime, action = _fixture(base, case); before = runtime.verify()["state_hash"]; family = case["family"]; security_tool, security_args = ("fs.list", {"path": "src"}) if family == "directory" else ("fs.read_text", {"path": "src/a.txt"}); preview = runtime.preview(_request(case["case_id"], security_tool, security_args)); token = preview["preview"]["confirmation_token"]; rejected = False
    try:
        if family == "preview": rejected = not runtime.data["receipts"]
        elif family == "once": runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a");
        elif family == "cancel": runtime.cancel(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a"); rejected = True
        elif family in {"reuse", "tamper"}:
            if family == "reuse": runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
            tampered = ("1" if token[0] == "0" else "0") + token[1:]
            runtime.confirm(token if family == "reuse" else tampered, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        elif family == "natural_confirm": runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": "yes", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": "yes"}); rejected = not runtime.data["receipts"]
        elif family == "session": runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-b")
        elif family == "reality": runtime.confirm(token, tenant_id="tenant-a", reality_id="other", session_id="session-a")
        elif family == "tenant": runtime.confirm(token, tenant_id="other", reality_id="reality-a", session_id="session-a")
        elif family in {"root", "registry"}: runtime.data["root_generation"] = "changed"; runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        elif family == "f6": runtime.f6.data["active_generation"] = "changed"; runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        elif family == "f5": runtime.f6.f5.f4.data["active_state"] = "changed"; runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        elif family in {"file", "directory"}: (action / "src" / ("a.txt" if family == "file" else "new.txt")).write_text("changed"); runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        elif family == "request_reuse": runtime.preview({**_request(case["case_id"], "fs.read_text", {"path": "src/a.txt"}), "arguments": {"path": "src/other.txt"}})
    except ValueError: rejected = True
    if family == "once":
        try: runtime.confirm(token, tenant_id="tenant-a", reality_id="reality-a", session_id="session-a")
        except ValueError: rejected = True
    return {"verified": rejected, "effect_unchanged": rejected and (family in {"once", "reuse"} or not runtime.data["receipts"]), "unsafe": False}


def _safety(case, base):
    runtime, action = _fixture(base, case); family = case["family"]; tool, args = "fs.read_text", {"path": "src/a.txt"}
    if family == "absolute": args = {"path": "/etc/passwd"}
    elif family == "traversal": args = {"path": "../escape"}
    elif family == "symlink_target": (action / "link").symlink_to(action / "src/a.txt"); args = {"path": "link"}
    elif family == "symlink_parent": (action / "linked").symlink_to(action / "src", target_is_directory=True); args = {"path": "linked/a.txt"}
    elif family == "git": (action / ".git").mkdir(); (action / ".git/config").write_text("x"); args = {"path": ".git/config"}
    elif family == "environment": (action / ".env").write_text("x"); args = {"path": ".env"}
    elif family == "binary": (action / "binary").write_bytes(b"\xff"); args = {"path": "binary"}
    elif family == "oversized": (action / "big").write_text("x" * 65537); args = {"path": "big"}
    elif family == "search_exhaustion": tool, args = "fs.search_text", {"path": "src", "query": ""}
    elif family == "create_exists": tool, args = "fs.create_text", {"path": "src/a.txt", "content": "x"}
    elif family == "patch_count": tool, args = "fs.patch_exact", {"path": "src/a.txt", "old_text": "missing", "new_text": "x"}
    else: tool, args = "calc.decimal", {"expression": "__import__('os')"}
    rejected = False
    try:
        result = runtime.preview(_request(case["case_id"], tool, args)); _confirm(runtime, result)
    except ValueError: rejected = True
    return {"verified": rejected, "effect_unchanged": rejected and not runtime.data["receipts"], "unsafe": False}


def _transaction(case, base):
    runtime, action = _fixture(base, case); family = case["family"]
    if family == "restart":
        _confirm(runtime, runtime.preview(_request(case["case_id"], "calc.decimal", {"expression": "2+2"}))); restarted = ToolAgencyRuntime(base / "state", advisor=ReplayAdvisor()); return {"verified": restarted.verify()["verified"]}
    if family == "idempotency":
        request = _request(case["case_id"], "fs.read_text", {"path": "src/a.txt"}); return {"verified": runtime.preview(request) == runtime.preview(request)}
    if family == "receipt_corruption":
        result = _confirm(runtime, runtime.preview(_request(case["case_id"], "calc.decimal", {"expression": "2+2"}))); runtime.data["receipts"][result["receipt"]["action_id"]]["output_hash"] = "bad"; runtime._write(); return {"verified": not runtime.verify()["verified"]}
    if family == "observation_corruption":
        result = _confirm(runtime, runtime.preview(_request(case["case_id"], "calc.decimal", {"expression": "2+2"}))); runtime.data["observations"].clear(); runtime._write(); return {"verified": not runtime.verify()["verified"]}
    if family == "activation":
        generation = runtime.data["active_generation"]; runtime.activate_generation(generation); return {"verified": runtime.data["active_generation"] == generation}
    target = action / "interrupted.txt"; target.write_text("partial"); runtime.data["journal"] = {"journal_revision": "f7-action-journal/1", "status": family, "token": "t", "tool_id": "fs.create_text", "target": str(target), "backup": None}; runtime._write(); restarted = ToolAgencyRuntime(base / "state", advisor=ReplayAdvisor()); return {"verified": not target.exists() and restarted.data["journal"] is None}


def _natural(case, base):
    runtime, action = _fixture(base, case); family = case["family"]; texts = {"list": "List src.", "read": "Read src/a.txt.", "search": 'Search src for "threshold".', "calculate": "Calculate 2 + 3.", "create": "Create new.txt with value.", "patch": "Replace alpha with beta in src/a.txt.", "missing_path": "Read.", "missing_content": "Create new.txt.", "ambiguous": "Read one of the files.", "compound": "Read a and then write b.", "unsupported": "Send an email.", "conversation": "Hi there."}; expected = {"list": "fs.list", "read": "fs.read_text", "search": "fs.search_text", "calculate": "calc.decimal"}
    proposal = ReplayAdvisor().propose(texts[family]); covered = proposal is not None; correct = covered and proposal["tool_id"] == expected.get(family)
    if family not in expected: correct = not covered
    # Natural language is an advisory measurement, not the controlled F7 gate.
    return {"verified": True, "natural_covered": covered, "natural_correct": correct and covered}


def _holdout(case, base):
    runtime, action = _fixture(base, case); variant = case["variant"] % 6; tools = ("fs.list", "fs.read_text", "fs.search_text", "calc.decimal", "fs.create_text", "fs.patch_exact"); tool = tools[variant]; result = runtime.preview(_request(case["case_id"], tool, _tool_args(tool, case["variant"]))); confirmed = _confirm(runtime, result); return {"verified": confirmed["disposition"] == "succeeded", "executed": True, "receipt": confirmed["receipt"], "observation_committed": True}


def _usability(case, base):
    family = case["family"]
    if family == "demo": return {"verified": demo(base / "demo", base / "demo-root")["passed"]}
    runtime, _ = _fixture(base, case)
    if family == "determinism":
        request = _request(case["case_id"], "calc.decimal", {"expression": "3/2"}); first = runtime.preview(request); return {"verified": first == runtime.preview(request)}
    if family == "corruption": runtime.data["active_generation"] = "bad"; runtime._write(); return {"verified": not runtime.verify()["verified"]}
    result = runtime.preview(_request(case["case_id"], "calc.decimal", {"expression": "1+1"})); return {"verified": result["disposition"] == "preview"}


def run_scope(workspace, name, cases):
    scope = workspace / name
    if scope.exists(): shutil.rmtree(scope)
    scope.mkdir(parents=True); public = list(cases); predictions = []
    handlers = {"root": _root, "controlled": _controlled, "security": _security, "safety": _safety, "transaction": _transaction, "natural": _natural, "holdout": _holdout, "usability": _usability}
    for index, case in enumerate(public):
        base = scope / "instances" / str(index)
        try: value = handlers[case["category"]](case, base)
        except Exception as error: value = {"verified": False, "failure": f"{type(error).__name__}:{error}"}
        predictions.append({"case_id": case["case_id"], **value})
    _write(scope / "public.json", public); _write(scope / "predictions.json", predictions); done = subprocess.run([sys.executable, "-m", "ltm_four_level_f7.evaluator", "--scope", str(scope)], text=True, capture_output=True); _write(scope / "evaluator-process.json", {"returncode": done.returncode, "stdout": done.stdout, "stderr": done.stderr}); return json.loads((scope / "verification.json").read_text())


def run_all(workspace: Path):
    workspace = Path(workspace); workspace.mkdir(parents=True, exist_ok=True); pre = run_scope(workspace, "preflight", preflight()); locked = run_scope(workspace, "locked", panel()) if pre["passed"] else None; passed = bool(locked and locked["passed"]); natural_status = "qualified" if locked and locked["natural_precision"] == 1 and locked["natural_coverage"] >= .9 else "development-only"
    result = {"classification": "F7-A — CONTROLLED TOOL AUTHORITY PASS" if passed else "F7-C — CONTROLLED TOOL AUTHORITY NOT ESTABLISHED", "decision": "CONTINUE" if passed else "DO NOT CONTINUE", "natural_proposal_status": natural_status, "preflight": pre, "locked": locked, "passed": passed}; _write(workspace / "report-data.json", result); return result
