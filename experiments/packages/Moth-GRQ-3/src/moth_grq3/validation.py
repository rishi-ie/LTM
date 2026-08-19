"""Strict schema and independent signed fixed-point expectation audit."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from moth.sessions import split_live_turn
from moth_grq.grammar import ParsedFact, ParsedRule, parse_question, parse_statement


def _exact_keys(
    value: dict[str, Any], required: set[str], optional: set[str] | None = None
) -> None:
    optional = optional or set()
    if not required <= value.keys() or not value.keys() <= required | optional:
        raise ValueError("GRQ3_SCHEMA_KEYS_INVALID")


def _depth(rules: list[ParsedRule]) -> int:
    nodes = {
        (*proposition.key, polarity)
        for rule in rules
        for proposition, polarity in (
            *rule.premises,
            (rule.consequent, rule.consequent_polarity),
        )
    }
    outgoing = defaultdict(set)
    indegree = dict.fromkeys(nodes, 0)
    for rule in rules:
        child = (*rule.consequent.key, rule.consequent_polarity)
        for proposition, polarity in rule.premises:
            parent = (*proposition.key, polarity)
            if child not in outgoing[parent]:
                outgoing[parent].add(child)
                indegree[child] += 1
    queue = deque(node for node, count in indegree.items() if count == 0)
    depth = dict.fromkeys(nodes, 0)
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child in outgoing[node]:
            depth[child] = max(depth[child], depth[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(nodes):
        raise ValueError("GRQ3_UNSUPPORTED_CYCLE")
    result = max(depth.values(), default=0)
    if result > 8:
        raise ValueError("GRQ3_DEPTH_LIMIT")
    return result


def _oracle(statements: list[str], question: str) -> str:
    facts: list[ParsedFact] = []
    rules: list[ParsedRule] = []
    for text in statements:
        parsed = parse_statement(text)
        if isinstance(parsed, ParsedFact):
            facts.append(parsed)
        elif isinstance(parsed, ParsedRule):
            rules.append(parsed)
        else:
            raise TypeError("GRQ3_UNREGISTERED_STATEMENT")
    _depth(rules)
    state = {(fact.proposition.key, fact.polarity) for fact in facts}
    for _ in range(9):
        previous = len(state)
        for rule in rules:
            if all((proposition.key, polarity) in state for proposition, polarity in rule.premises):
                state.add((rule.consequent.key, rule.consequent_polarity))
        if len(state) == previous:
            break
    _construction, target = parse_question(question)
    positive = (target.key, 1) in state
    negative = (target.key, -1) in state
    if positive and negative:
        return "tension"
    if positive:
        return "true"
    if negative:
        return "false"
    return "unknown"


def validate_case(case: dict[str, Any]) -> None:
    _exact_keys(
        case,
        {"case_id", "category", "session_id", "turns", "checkpoints"},
        {"hidden_gold", "intervention"},
    )
    turns = case["turns"]
    if not isinstance(turns, list) or not turns or len(turns) > 12:
        raise ValueError("GRQ3_TURN_COUNT_INVALID")
    active: dict[str, dict[int, tuple[str, ...]]] = defaultdict(dict)
    statement_count = 0
    checkpoints = defaultdict(list)
    for checkpoint in case["checkpoints"]:
        _exact_keys(
            checkpoint,
            {"checkpoint_id", "after_turn", "question", "expected"},
            {"hidden_state", "proof_path"},
        )
        after = checkpoint["after_turn"]
        if not isinstance(after, int) or after < 0 or after >= len(turns):
            raise ValueError("GRQ3_CHECKPOINT_TURN_INVALID")
        parse_question(checkpoint["question"])
        if checkpoint["expected"] not in {"true", "false", "tension", "unknown"}:
            raise ValueError("GRQ3_EXPECTED_INVALID")
        checkpoints[after].append(checkpoint)
    if not case["checkpoints"] or len(case["checkpoints"]) > 3:
        raise ValueError("GRQ3_CHECKPOINT_COUNT_INVALID")
    default_session = case["session_id"]
    for index, turn in enumerate(turns):
        speaker = turn.get("speaker")
        if speaker == "user":
            _exact_keys(turn, {"speaker", "text"}, {"session_id"})
            session = turn.get("session_id", default_session)
            statements, question = split_live_turn(turn["text"])
            if question:
                raise ValueError("GRQ3_INLINE_QUESTION_UNSUPPORTED")
            if any(parse_statement(statement) is None for statement in statements):
                raise ValueError("GRQ3_UNREGISTERED_STATEMENT")
            if statements:
                active[session][index] = statements
                statement_count += len(statements)
        elif speaker == "assistant":
            _exact_keys(turn, {"speaker", "text"}, {"session_id"})
        elif speaker == "forget":
            _exact_keys(turn, {"speaker", "text", "turn_index"})
            target = turn["turn_index"]
            if not isinstance(target, int) or target >= index:
                raise ValueError("GRQ3_FORGET_NOT_PRIOR")
            target_session = next(
                (session for session, values in active.items() if target in values), None
            )
            if target_session is None:
                raise ValueError("GRQ3_FORGET_TARGET_NOT_ACTIVE_USER_TURN")
            active[target_session].pop(target)
        else:
            raise ValueError("GRQ3_SPEAKER_INVALID")
        for checkpoint in checkpoints[index]:
            statements = [
                statement
                for values in active[default_session].values()
                for statement in values
            ]
            actual = _oracle(statements, checkpoint["question"])
            if actual != checkpoint["expected"]:
                raise ValueError(
                    f"GRQ3_EXPECTATION_MISMATCH:{checkpoint['checkpoint_id']}:{actual}"
                )
    if statement_count > 16:
        raise ValueError("GRQ3_STATEMENT_LIMIT")


def validate_panel(panel: dict[str, Any], *, blind: bool) -> None:
    required = {"revision", "lane", "cases", "controls"}
    optional = {"freeze_sha256", "evaluator_identity", "manifest_sha256"}
    _exact_keys(panel, required, optional)
    if panel["revision"] != "moth-grq3-panel/1":
        raise ValueError("GRQ3_PANEL_REVISION_INVALID")
    count = 80 if blind else 30
    if len(panel["cases"]) != count or len(panel["controls"]) != count:
        raise ValueError("GRQ3_PANEL_COUNT_INVALID")
    identifiers = []
    for item in panel["cases"]:
        validate_case(item)
        identifiers.append(item["case_id"])
    for item in panel["controls"]:
        if blind and not item["case_id"].startswith("control-"):
            raise ValueError("GRQ3_CONTROL_ID_INVALID")
        validate_case(item)
        identifiers.append(item["case_id"])
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("GRQ3_CASE_ID_DUPLICATE")
