"""Terminal shell for the isolated Parasite 0.3 instance."""

from __future__ import annotations

import json


def _render(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def run(runtime, session_id: str) -> int:
    sequence = sum(1 for row in runtime.store.data["turns"].values() if row["session_id"] == session_id)
    print(f'Parasite 0.3 — Root-attention compiler; session “{session_id}”. Type /help.')
    while True:
        try:
            text = input("you> ").strip()
        except EOFError:
            print("\nGoodbye.")
            return 0
        except KeyboardInterrupt:
            print("\nCancelled.")
            continue
        if not text:
            continue
        if text.startswith("/"):
            command, _, argument = text[1:].partition(" ")
            if command in {"exit", "quit"}:
                print("Goodbye.")
                return 0
            if command == "help":
                print("Commands: /inspect, /topology, /source ID, /confirm TOKEN, /clear, /exit")
            elif command == "inspect":
                print(_render(runtime.inspect(session_id)))
            elif command == "topology":
                print(_render(runtime.topology(session_id)))
            elif command == "source":
                print(runtime.store.envelope(argument).text if argument else "Usage: /source ID")
            elif command == "confirm":
                print(_render(runtime.confirm(argument)) if argument else "Usage: /confirm TOKEN")
            elif command == "clear":
                runtime.clear_session(session_id)
                print("Session topology cleared.")
            else:
                print("Unknown command. Type /help.")
            continue
        sequence += 1
        result = runtime.turn(text=text, session_id=session_id, turn_id=f"chat:{session_id}:{sequence:08d}")
        print("parasite> " + result["response_text"])
