from __future__ import annotations

from pathlib import Path
import shutil

from .model import QwenBridge, ReplayBridge, default_snapshot
from .runtime import NaturalRuntime


def _classifier(text):
    value = text.casefold()
    if any(word in value for word in ("external tool", "send email", "delete file", "run command")): return "unsupported"
    if value.startswith(("hi", "hello")): return "greeting"
    if "what can you do" in value: return "capabilities"
    if value.startswith(("is ", "can ", "so can")): return "question"
    if value.startswith(("maybe", "perhaps")): return "uncertain"
    if value.startswith(("if ", "when ")): return "rule"
    if "permanent" in value: return "assertion"
    if value.startswith("forget"): return "retraction"
    if value.startswith("confirm"): return "confirm"
    return "assertion"


def demo(workspace: Path, bridge=None):
    if workspace.exists(): shutil.rmtree(workspace)
    # CLI/demo use the qualified offline model. Tests and the locked state
    # harness pass ReplayBridge explicitly so they do not acquire a hidden path.
    runtime = NaturalRuntime(workspace, bridge=bridge or QwenBridge(default_snapshot())); runtime.init()
    def say(index, text, session="session-a"):
        return runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": f"demo-{index}", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "text": text})
    greeting = say(1, "Hi there."); assertion = say(2, "The northern gate is open."); answer = say(3, "Is the northern gate open?"); unknown = say(4, "Can we travel north?"); uncertain = say(5, "Maybe the southern gate is open."); preview = say(6, "Remember permanently that the southern gate is open."); confirmed = say(7, "Confirm it."); persistent = say(8, "Is the southern gate open?", "session-b")
    ok = greeting["disposition"] == "greeting" and assertion["disposition"] == "committed" and answer["disposition"] == "candidate" and unknown["disposition"] == "unknown" and uncertain["disposition"] == "uncertain" and preview["disposition"] == "preview" and confirmed["disposition"] == "committed" and persistent["disposition"] == "candidate" and runtime.verify()["verified"]
    return {"passed": ok, "turns": [greeting["response_text"], assertion["response_text"], answer["response_text"], unknown["response_text"], uncertain["response_text"], preview["response_text"], persistent["response_text"]], "verification": runtime.verify()}
