"""Small terminal REPL for the v0.7 field runtime."""

from __future__ import annotations

import json
from pathlib import Path

from ltm.compiler.contracts import digest


def _render(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def _sequence(runtime, session_id: str) -> int:
    prefix = f"chat:{session_id}:"
    values = []
    for source_id in runtime.store.data["sources"]:
        if source_id.startswith(prefix):
            try:
                values.append(int(source_id[len(prefix):]))
            except ValueError:
                continue
    return max(values, default=0)


def run(runtime, session_id: str) -> int:
    sequence = _sequence(runtime, session_id)
    print(f'Parasite v0.7 — vector Mumbrane field — session “{session_id}”. Type /help.')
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
                print("Commands: /inspect, /field, /evidence, /source ID, /weight FILE, /confirm TOKEN, /clear, /exit")
            elif command == "inspect":
                print(_render(runtime.inspect(session_id)))
            elif command == "field":
                print(_render(runtime.field(session_id)))
            elif command == "evidence":
                value = runtime.inspect(session_id)
                print(_render({key: value[key] for key in value if "evidence" in key}))
            elif command == "source":
                print(runtime.store.envelope(argument).text if argument else "Usage: /source ID")
            elif command == "weight":
                path = Path(argument)
                if not argument or not path.is_file():
                    print("Usage: /weight FILE")
                else:
                    source_id = f"weight:{path.name}:{digest(path.read_bytes())[:12]}"
                    print(_render(runtime.ingest(text=path.read_text(encoding="utf-8"),
                                                 source_id=source_id, tier="weight")))
            elif command == "confirm":
                print(_render(runtime.confirm(argument)) if argument else "Usage: /confirm TOKEN")
            elif command == "clear":
                runtime.clear_session(session_id)
                print("Session Mumbranes and transcript cleared.")
            else:
                print("Unknown command. Type /help.")
            continue
        sequence += 1
        turn_id = f"chat:{session_id}:{sequence:08d}"
        try:
            result = runtime.turn(text=text, session_id=session_id, turn_id=turn_id)
            print("parasite> " + result["response_text"])
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            sequence -= 1
            print(f"parasite> Turn failed safely: {exc}")


__all__ = ["run"]
