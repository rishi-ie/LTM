from __future__ import annotations

from pathlib import Path
import shutil

from .runtime import ConversationalRuntime
from .templates import primary_source, root_template


def demo(workspace: Path):
    if workspace.exists(): shutil.rmtree(workspace)
    runtime = ConversationalRuntime(workspace); runtime.init(root_template(), primary_source())
    def turn(index, text, session="session-a"):
        return runtime.turn({"turn_revision": "controlled-conversation/1", "turn_id": f"demo-{index}", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "text": text})
    identity = turn(1, "Who are you?"); session = turn(2, 'Assume for this session: positive "the northern gate is open".'); local = turn(3, 'Is "the northern gate is open" supported?'); isolated = turn(4, 'Is "the northern gate is open" supported?', "session-b"); preview = turn(5, 'Propose for this reality: positive "the southern gate is open".'); confirmed = turn(6, "confirm " + preview["confirmation_token"]); persistent = turn(7, 'Is "the southern gate is open" supported?', "session-b"); before_clear = runtime.f4.data["active_state"]; cleared = turn(8, "Clear this session."); runtime.activate_state(before_clear); rollback = turn(9, 'Is "the northern gate is open" supported?')
    ok = identity["disposition"] == "identity" and session["disposition"] == "committed" and local["disposition"] == "candidate" and isolated["disposition"] == "unknown" and preview["semantic_state_before"] == preview["semantic_state_after"] and confirmed["disposition"] == "committed" and persistent["disposition"] == "candidate" and cleared["disposition"] == "committed" and rollback["disposition"] == "candidate" and runtime.verify()["verified"]
    return {"passed": ok, "identity": identity["response_text"], "session_answer": local["response_text"], "isolated_answer": isolated["response_text"], "weight_preview": preview["response_text"], "persistent_answer": persistent["response_text"], "rollback_answer": rollback["response_text"]}
