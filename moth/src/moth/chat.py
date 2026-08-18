"""Interactive Moth terminal conversation."""

from __future__ import annotations

import shlex
from pathlib import Path

from .runtime import MothRuntime

HELP = """Commands: /help /dimensions /dimension use ID /dimension remove ID /field
/state /why /evidence /turns /forget HASH /replay HASH /verify /new-session ID /exit"""


def run_chat(runtime: MothRuntime, session_id: str = "main", no_minimax: bool = False) -> int:
    print(f"workspace: {runtime.store.workspace}")
    print(f"session: {session_id}")
    print("live compilation: enabled")
    print("dimensions: " + ", ".join(runtime.active_dimensions(session_id)))
    last = None
    included_sources: set[str] | None = None
    excluded_sources: set[str] = set()
    while True:
        try:
            text = input("moth> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            continue
        if text.startswith("/"):
            parts = shlex.split(text)
            command = parts[0]
            try:
                if command == "/exit":
                    return 0
                if command == "/help":
                    print(HELP)
                elif command == "/dimensions":
                    print("\n".join(item["dimension_id"] for item in runtime.dimensions()))
                elif command == "/dimension" and len(parts) == 3 and parts[1] == "use":
                    print(", ".join(runtime.activate_dimension(session_id, parts[2])))
                elif command == "/dimension" and len(parts) == 3 and parts[1] == "remove":
                    print(", ".join(runtime.deactivate_dimension(session_id, parts[2])))
                elif command == "/field":
                    print(runtime.field(session_id))
                elif command == "/state":
                    print(last.candidates if last else "No result yet.")
                elif command == "/why":
                    print("\n".join(last.lineage) if last else "No result yet.")
                elif command == "/alternatives":
                    print(last.candidates if last else "No result yet.")
                elif command == "/evidence":
                    print(last.evidence if last else "No result yet.")
                elif command == "/turns":
                    overlay = runtime.store.overlay(session_id)
                    print(overlay["active_turns"] if overlay else [])
                elif command == "/source" and len(parts) == 2:
                    print(runtime.store.read_json(runtime.store.base / "sources" / f"{parts[1]}.json"))
                elif command == "/scope" and len(parts) == 1:
                    print({"included": included_sources, "excluded": sorted(excluded_sources)})
                elif command == "/scope" and len(parts) > 2 and parts[1] == "use":
                    included_sources = set(parts[2:])
                    excluded_sources.clear()
                    print({"included": sorted(included_sources)})
                elif command == "/scope" and len(parts) > 2 and parts[1] == "exclude":
                    excluded_sources.update(parts[2:])
                    print({"excluded": sorted(excluded_sources)})
                elif command == "/forget" and len(parts) == 2:
                    print(runtime.store.forget_turn(session_id, parts[1]))
                elif command == "/promote" and "--tier" in parts and "--source-id" in parts:
                    turn = runtime.store.read_json(
                        runtime.store.base / "sessions" / session_id / "turns" / f"{parts[1]}.json"
                    )
                    tier = parts[parts.index("--tier") + 1]
                    source_id = parts[parts.index("--source-id") + 1]
                    print(runtime.compile(source_id=source_id, text=turn["text"], tier=tier, scope_id="global"))
                elif command == "/compile" and len(parts) == 4:
                    print(
                        runtime.compile(
                            source_id=parts[2],
                            text=Path(parts[3]).read_text(encoding="utf-8"),
                            tier=parts[1],
                            scope_id="global",
                        )
                    )
                elif command == "/retract" and len(parts) == 2:
                    print(runtime.store.retract_source(parts[1]))
                elif command == "/replay" and len(parts) == 2:
                    last = runtime.replay(parts[1])
                    print(last.response_text)
                elif command == "/verify":
                    print(runtime.store.verify())
                elif command == "/new-session" and len(parts) == 2:
                    session_id = parts[1]
                    last = None
                    print(f"session: {session_id}")
                elif command == "/clear":
                    overlay = runtime.store.overlay(session_id)
                    for turn_hash in list(overlay["active_turns"] if overlay else []):
                        runtime.store.forget_turn(session_id, turn_hash)
                    last = None
                    print("session overlay cleared")
                else:
                    print("Unsupported command. Use /help.")
            except Exception as exc:  # noqa: BLE001 - terminal boundary must survive command errors
                print(f"error: {exc}")
            continue
        try:
            effective = included_sources
            if effective is None and excluded_sources:
                effective = {
                    item["source"]["source_id"]
                    for item in runtime.store.scoped_artifacts(session_id, "global")
                    if item["source"]["source_id"] not in excluded_sources
                }
            turn, result = runtime.chat_turn(
                session_id,
                text,
                use_minimax=not no_minimax,
                source_ids=effective,
            )
            if turn and not result:
                print(f"Compiled live evidence: {turn}")
            if result:
                last = result
                print(result.response_text)
                print(f"result: {result.result_sha256}")
        except Exception as exc:  # noqa: BLE001 - terminal boundary must remain interactive
            print(f"error: {exc}")
