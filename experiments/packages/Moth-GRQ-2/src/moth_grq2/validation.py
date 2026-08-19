"""Independent panel validation performed before blind execution."""

from __future__ import annotations

from typing import Any

from moth.sessions import split_live_turn
from moth_grq.grammar import parse_question, parse_statement


def validate_conversation(case: dict[str, Any]) -> None:
    turns = case.get("turns")
    if not isinstance(turns, list) or not turns or len(turns) > 12:
        raise ValueError("GRQ2_TURN_COUNT_INVALID")
    default_session = case.get("session_id", "main")
    active: dict[int, str] = {}
    statement_count = 0
    for index, turn in enumerate(turns):
        speaker = turn.get("speaker")
        if speaker == "user":
            statements, question = split_live_turn(turn.get("text", ""))
            statement_count += len(statements)
            if any(parse_statement(statement) is None for statement in statements):
                raise ValueError("GRQ2_UNREGISTERED_STATEMENT")
            if statements:
                active[index] = turn.get("session_id", default_session)
            if question:
                parse_question(question)
        elif speaker == "forget":
            target = turn.get("turn_index")
            if not isinstance(target, int) or target >= index:
                raise ValueError("GRQ2_FORGET_NOT_PRIOR")
            if target not in active:
                raise ValueError("GRQ2_FORGET_TARGET_NOT_ACTIVE_COMPILED_USER_TURN")
            active.pop(target)
        elif speaker != "assistant":
            raise ValueError("GRQ2_SPEAKER_INVALID")
    if statement_count > 16:
        raise ValueError("GRQ2_STATEMENT_LIMIT")
    checkpoints = case.get("checkpoints")
    if not isinstance(checkpoints, list) or not checkpoints or len(checkpoints) > 3:
        raise ValueError("GRQ2_CHECKPOINT_COUNT_INVALID")
    for checkpoint in checkpoints:
        after = checkpoint.get("after_turn")
        if not isinstance(after, int) or after < 0 or after >= len(turns):
            raise ValueError("GRQ2_CHECKPOINT_TURN_INVALID")
        if checkpoint.get("expected") not in {"true", "false", "tension", "unknown"}:
            raise ValueError("GRQ2_EXPECTED_DISPOSITION_INVALID")
        parse_question(checkpoint.get("question", ""))


def validate_panel(panel: dict[str, Any], *, blind: bool) -> None:
    expected_revision = "moth-grq2-panel/1"
    if panel.get("revision") != expected_revision:
        raise ValueError("GRQ2_PANEL_REVISION_INVALID")
    expected_count = 80 if blind else 30
    if len(panel.get("cases", ())) != expected_count or len(
        panel.get("controls", ())
    ) != expected_count:
        raise ValueError("GRQ2_PANEL_COUNT_INVALID")
    identifiers = []
    for case in panel["cases"]:
        validate_conversation(case)
        identifiers.append(case.get("case_id"))
    for case in panel["controls"]:
        if blind and not str(case.get("case_id", "")).startswith("control-"):
            raise ValueError("GRQ2_CONTROL_ID_INVALID")
        validate_conversation(case)
        identifiers.append(case.get("case_id"))
    if len(set(identifiers)) != len(identifiers) or None in identifiers:
        raise ValueError("GRQ2_CASE_ID_INVALID")
