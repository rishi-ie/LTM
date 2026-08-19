"""Deterministic public preflight conversations."""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path


def _case(case_id, turns, question, expected, category, *, checkpoints=None):
    return {
        "case_id": case_id,
        "category": category,
        "session_id": "main",
        "turns": [{"speaker": "user", "text": text} for text in turns],
        "checkpoints": checkpoints
        or [{"checkpoint_id": "final", "after_turn": len(turns) - 1, "question": question, "expected": expected}],
    }


def public_panel() -> dict:
    cases, controls = [], []
    for index in range(3):
        prefix = f"Public{index}"
        project = f"Project {prefix}"
        release = f"Release {prefix}"
        service = f"Service {prefix}"
        test = f"Test {prefix}"

        cases.append(
            _case(
                f"direct-{index}",
                [f"{project} is ready." if index != 1 else f"{project} is not ready."],
                f"Is {project} ready?",
                "false" if index == 1 else "true",
                "direct",
            )
        )
        controls.append(
            _case(
                f"direct-{index}-control",
                [f"{project} is not ready." if index != 1 else f"{project} is ready."],
                f"Is {project} ready?",
                "true" if index == 1 else "false",
                "negate-premise",
            )
        )

        cases.append(
            _case(
                f"one-hop-{index}",
                [
                    f"{project} is approved.",
                    f"If {project} is approved, then {release} is ready.",
                ],
                f"Is {release} ready?",
                "true",
                "one-hop",
            )
        )
        controls.append(
            _case(
                f"one-hop-{index}-control",
                [f"If {project} is approved, then {release} is ready."],
                f"Is {release} ready?",
                "unknown",
                "remove-premise",
            )
        )

        mid = f"Service Mid{index}"
        cases.append(
            _case(
                f"multi-hop-{index}",
                [
                    f"{project} is approved.",
                    f"If {project} is approved, then {release} is ready.",
                    f"If {release} is ready, then {mid} is active.",
                    f"If {mid} is active, then {service} is available.",
                ],
                f"Is {service} available?",
                "true",
                "two-to-four-hop",
            )
        )
        controls.append(
            _case(
                f"multi-hop-{index}-control",
                [
                    f"{project} is approved.",
                    f"If {project} is approved, then {release} is ready.",
                    f"If {mid} is active, then {service} is available.",
                ],
                f"Is {service} available?",
                "unknown",
                "remove-middle-rule",
            )
        )

        nodes = [f"Project Deep{index}{letter}" for letter in "ABCDEFGH"]
        deep_turns = [f"{nodes[0]} is active."] + [
            f"If {left} is active, then {right} is active."
            for left, right in pairwise(nodes)
        ]
        cases.append(
            _case(
                f"deep-{index}",
                deep_turns,
                f"Is {nodes[-1]} active?",
                "true",
                "five-to-eight-hop",
            )
        )
        reversed_turns = deep_turns.copy()
        reversed_turns[4] = f"If {nodes[4]} is active, then {nodes[3]} is active."
        controls.append(
            _case(
                f"deep-{index}-control",
                reversed_turns,
                f"Is {nodes[-1]} active?",
                "unknown",
                "reverse-rule",
            )
        )

        cases.append(
            _case(
                f"conjunction-{index}",
                [
                    f"{project} is approved.",
                    f"{test} is passing.",
                    f"If {project} is approved and {test} is passing, then {release} is ready.",
                ],
                f"Is {release} ready?",
                "true",
                "conjunction",
            )
        )
        controls.append(
            _case(
                f"conjunction-{index}-control",
                [
                    f"{project} is approved.",
                    f"If {project} is approved and {test} is passing, then {release} is ready.",
                ],
                f"Is {release} ready?",
                "unknown",
                "remove-conjunct",
            )
        )

        cases.append(
            _case(
                f"signed-{index}",
                [
                    f"{project} is not blocked.",
                    f"If {project} is not blocked, then {release} is not delayed.",
                ],
                f"Is {release} delayed?",
                "false",
                "signed-rule",
            )
        )
        controls.append(
            _case(
                f"signed-{index}-control",
                [
                    f"{project} is blocked.",
                    f"If {project} is not blocked, then {release} is not delayed.",
                ],
                f"Is {release} delayed?",
                "unknown",
                "signed-premise-change",
            )
        )

        cases.append(
            _case(
                f"tension-{index}",
                [f"{service} is available.", f"{service} is not available."],
                f"Is {service} available?",
                "tension",
                "tension",
            )
        )
        controls.append(
            _case(
                f"tension-{index}-control",
                [f"{service} is available."],
                f"Is {service} available?",
                "true",
                "remove-opposition",
            )
        )

        cases.append(
            _case(
                f"unknown-{index}",
                [f"{project} is approved."],
                f"Is {release} ready?",
                "unknown",
                "missing-premise",
            )
        )
        controls.append(
            _case(
                f"unknown-{index}-control",
                [
                    f"{project} is approved.",
                    f"If {project} is approved, then {release} is ready.",
                ],
                f"Is {release} ready?",
                "true",
                "add-premise",
            )
        )

        cases.append(
            {
                "case_id": f"checkpoint-{index}",
                "category": "checkpoint",
                "session_id": "main",
                "turns": [
                    {"speaker": "user", "text": f"{project} is approved."},
                    {
                        "speaker": "user",
                        "text": f"If {project} is approved, then {release} is ready.",
                    },
                    {"speaker": "user", "text": f"{release} is not ready."},
                ],
                "checkpoints": [
                    {
                        "checkpoint_id": "before-rule",
                        "after_turn": 0,
                        "question": f"Is {release} ready?",
                        "expected": "unknown",
                    },
                    {
                        "checkpoint_id": "after-rule",
                        "after_turn": 1,
                        "question": f"Is {release} ready?",
                        "expected": "true",
                    },
                    {
                        "checkpoint_id": "after-opposition",
                        "after_turn": 2,
                        "question": f"Is {release} ready?",
                        "expected": "tension",
                    },
                ],
            }
        )
        controls.append(
            _case(
                f"checkpoint-{index}-control",
                [
                    f"{project} is approved.",
                    f"If {project} is approved, then {release} is ready.",
                    f"{release} is not ready.",
                ],
                f"Is {release} ready?",
                "tension",
                "late-opposition",
            )
        )

        cases.append(
            {
                "case_id": f"session-{index}",
                "category": "session",
                "session_id": "main",
                "turns": [
                    {"speaker": "assistant", "text": f"{service} is available."},
                    {"speaker": "user", "text": "Hello."},
                    {"speaker": "user", "text": f"{project} is approved.", "session_id": "other"},
                    {"speaker": "user", "text": f"{service} remains stable."},
                ],
                "checkpoints": [
                    {
                        "checkpoint_id": "assistant-isolation",
                        "after_turn": 3,
                        "question": f"Is {service} available?",
                        "expected": "unknown",
                    },
                    {
                        "checkpoint_id": "valid-local",
                        "after_turn": 3,
                        "question": f"Is {service} stable?",
                        "expected": "true",
                    },
                ],
            }
        )
        controls.append(
            _case(
                f"session-{index}-control",
                [f"{service} is available.", f"{service} remains stable."],
                f"Is {service} available?",
                "true",
                "assistant-to-user",
            )
        )
    payload = {
        "revision": "moth-grq-panel/1",
        "lane": "preflight",
        "cases": cases,
        "controls": controls,
    }
    return payload


def write_public_panel(path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(public_panel(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
