"""Interactive terminal shell for the qualified local Parasite conversation stack."""

from __future__ import annotations

import json
from pathlib import Path

from ltm_four_level_f61.runtime import CalibratedNaturalRuntime
from ltm_four_level_f61.templates import primary_source, root_template


def _line(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


class Chat:
    """Small stdlib REPL; semantic authority remains in F6.1 → F5 → F4."""

    def __init__(self, workspace: str | Path, session: str, *, snapshot: str | Path | None = None):
        self.workspace = Path(workspace) / "chat"
        self.session = session
        self.runtime = CalibratedNaturalRuntime(self.workspace, snapshot=snapshot)
        if self.runtime.data["active_generation"] is None:
            self.runtime.init(root_template(), primary_source())
        self.tenant = self.runtime.data["tenant_id"]
        self.reality = self.runtime.data["reality_id"]
        self.sequence = len(self.runtime.data["turns"])

    def _turn(self, text: str, *, mode: str = "natural") -> dict:
        self.sequence += 1
        return self.runtime.turn({
            "turn_revision": "natural-conversation/1",
            "turn_id": f"chat:{self.session}:{self.sequence:08d}",
            "tenant_id": self.tenant,
            "reality_id": self.reality,
            "session_id": self.session,
            "text": text,
            "mode": mode,
        })

    def _controlled(self, text: str) -> dict:
        """Keep the F5 fallback usable when the local model cannot load."""
        self.sequence += 1
        return self.runtime.f5.turn({
            "turn_revision": "controlled-conversation/1",
            "turn_id": f"chat-controlled:{self.session}:{self.sequence:08d}",
            "tenant_id": self.tenant,
            "reality_id": self.reality,
            "session_id": self.session,
            "text": text,
        })

    def _command(self, source: str) -> tuple[bool, str | None]:
        command, _, argument = source[1:].partition(" ")
        if command in {"exit", "quit"}:
            return False, "Goodbye."
        if command == "help":
            return True, "Commands: /status, /inspect, /verify, /history, /explain [TURN_ID], /clear, /controlled TEXT, /paste, /exit"
        if command == "status":
            info = self.runtime.inspect(self.session)
            return True, f"Reality: {self.reality}; session: {self.session}; model: {info['model_device']}; verified: {self.runtime.verify()['verified']}."
        if command == "inspect": return True, _line(self.runtime.inspect(self.session))
        if command == "verify": return True, _line(self.runtime.verify())
        if command == "history":
            rows = [{"turn_id": key, "text": row["turn"]["text"], "disposition": row["result"]["disposition"]} for key, row in self.runtime.data["turns"].items() if row["turn"]["session_id"] == self.session]
            return True, _line(rows)
        if command == "explain":
            turn_id = argument or next(reversed(self.runtime.data["turns"]), None)
            return True, _line(self.runtime.explain(turn_id)) if turn_id else "No turns recorded."
        if command == "clear":
            result = self._controlled("Clear this session.")
            return True, result.get("response_text", "Session context cleared.")
        if command == "controlled":
            if not argument: return True, "Usage: /controlled CONTROLLED_COMMAND"
            result = self._controlled(argument)
            return True, result.get("response_text", _line(result))
        if command == "paste":
            return True, self._paste()
        return True, "Unknown command. Type /help."

    @staticmethod
    def _paste() -> str:
        print("Paste mode. Finish with a line containing only .")
        rows = []
        while True:
            try: row = input("... ")
            except EOFError: break
            if row == ".": break
            rows.append(row)
        return "\n".join(rows)

    def run(self) -> int:
        info = self.runtime.inspect(self.session)
        print(f'Parasite 0.2 — reality “{self.reality}”, session “{self.session}”')
        print(f'Natural bridge: Qwen3-4B ({info["model_device"]}; loads on first natural turn). Type /help.')
        print("If CPU inference is slow, use /controlled for the deterministic local fallback.")
        while True:
            try: source = input("you> ").strip()
            except KeyboardInterrupt:
                print("\nCancelled."); continue
            except EOFError:
                print("\nGoodbye."); return 0
            if not source: continue
            if source.startswith("/"):
                keep, output = self._command(source)
                if output: print("parasite> " + output)
                if not keep: return 0
                if source.startswith("/paste") and output:
                    source = output
                else: continue
            try:
                result = self._turn(source)
                print("parasite> " + result.get("response_text", _line(result)))
            except KeyboardInterrupt:
                print("\nparasite> Inference cancelled. No state was changed.")
            except Exception as error:  # noqa: BLE001 - historical terminal safety boundary
                print(f"parasite> Safe failure: {type(error).__name__}. No state was changed.")


def main(workspace: str | Path, session: str, snapshot: str | Path | None = None) -> int:
    return Chat(workspace, session, snapshot=snapshot).run()
