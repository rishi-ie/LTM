from __future__ import annotations

import re

from .contracts import (
    BenchmarkQuestion,
    CompiledTaskGraph,
    CompilerEvent,
    TaskAtom,
    TaskFactor,
    digest,
)
from .field import operations_for
from .policy import has

_BOOL_TOKEN = re.compile(r"true|false|and|or|not|\(|\)", re.IGNORECASE)


def _atom(label: str) -> TaskAtom:
    return TaskAtom(digest(label)[:20], label)


def _graph(
    question: BenchmarkQuestion,
    atoms: list[TaskAtom],
    factors: list[TaskFactor],
    clamps: list[str],
    candidates: list[str],
    events: list[CompilerEvent],
) -> CompiledTaskGraph:
    graph_hash = digest(
        {
            "question": question.question_id,
            "atoms": atoms,
            "factors": factors,
            "clamps": clamps,
            "candidates": candidates,
        }
    )
    return CompiledTaskGraph(
        question.question_id,
        question.family,
        tuple(atoms),
        tuple(factors),
        tuple(clamps),
        tuple(candidates),
        tuple(events),
        graph_hash,
    )


def _boolean(question: BenchmarkQuestion, operations: frozenset[str], policy) -> CompiledTaskGraph:
    if not {"truth_table", "negation", "conjunction", "disjunction"}.issubset(operations):
        return _graph(question, [], [], [], [], [CompilerEvent("knowledge", "missing")])
    match = re.search(r"Boolean expression:\s*(.+?)\.\s*Choices:", question.raw_text, re.IGNORECASE)
    if not match:
        raise ValueError("BOOLEAN_TEXT_INVALID")
    tokens = [token.lower() for token in _BOOL_TOKEN.findall(match.group(1))]
    if not tokens or "".join(tokens) != re.sub(r"\s+", "", match.group(1).lower()):
        raise ValueError("BOOLEAN_TOKENS_INVALID")
    if not has(policy, "inner_before_outer"):
        return _graph(question, [], [], [], [], [CompilerEvent("policy", "precedence_missing")])
    output: list[str] = []
    stack: list[str] = []
    precedence = {"not": 3, "and": 2, "or": 1}
    for token in tokens:
        if token in {"true", "false"}:
            output.append(token)
        elif token in precedence:
            while stack and stack[-1] in precedence and precedence[stack[-1]] >= precedence[token]:
                output.append(stack.pop())
            stack.append(token)
        elif token == "(":
            stack.append(token)
        else:
            while stack and stack[-1] != "(":
                output.append(stack.pop())
            if not stack:
                raise ValueError("BOOLEAN_PARENS_INVALID")
            stack.pop()
    while stack:
        if stack[-1] == "(":
            raise ValueError("BOOLEAN_PARENS_INVALID")
        output.append(stack.pop())
    atoms: list[TaskAtom] = []
    factors: list[TaskFactor] = []
    values: list[str] = []
    clamps: list[str] = []
    for index, token in enumerate(output):
        if token in {"true", "false"}:
            atom = _atom(f"{question.question_id}:leaf:{index}")
            atoms.append(atom)
            values.append(atom.atom_id)
            clamps.append(atom.atom_id if token == "true" else f"!{atom.atom_id}")
        else:
            if token == "not":
                inputs = (values.pop(),)
            else:
                right, left = values.pop(), values.pop()
                inputs = (left, right)
            atom = _atom(f"{question.question_id}:op:{index}")
            atoms.append(atom)
            values.append(atom.atom_id)
            factors.append(TaskFactor(f"f-{index}", inputs, atom.atom_id, token))
    if len(values) != 1:
        raise ValueError("BOOLEAN_STRUCTURE_INVALID")
    root = values[0]
    candidates = []
    for choice in question.answer_choices:
        atom = _atom(f"{question.question_id}:choice:{choice}")
        atoms.append(atom)
        candidates.append(atom.atom_id)
        factors.append(
            TaskFactor(
                f"answer-{choice}",
                (root,),
                atom.atom_id,
                "choice_true" if choice.lower() == "true" else "choice_false",
            )
        )
    return _graph(
        question, atoms, factors, clamps, candidates, [CompilerEvent("parse", "boolean_postfix")]
    )


def _shuffle(question: BenchmarkQuestion, operations: frozenset[str], policy) -> CompiledTaskGraph:
    if not {"swap", "persistence", "initial_assignment"}.issubset(operations):
        return _graph(question, [], [], [], [], [CompilerEvent("knowledge", "missing")])
    initial = re.search(r"Initial order:\s*([^\.]+)", question.raw_text, re.IGNORECASE)
    swaps = re.findall(r"Swap\s+([\w-]+)\s+with\s+([\w-]+)", question.raw_text, re.IGNORECASE)
    target = re.search(r"where is\s+([\w-]+)\?", question.raw_text, re.IGNORECASE)
    if not initial or not target:
        raise ValueError("SHUFFLE_TEXT_INVALID")
    if not has(policy, "chronological_transition"):
        return _graph(question, [], [], [], [], [CompilerEvent("policy", "chronology_missing")])
    entities = [item.strip() for item in initial.group(1).split(",")]
    wanted = target.group(1).lower()
    if wanted not in {item.lower() for item in entities}:
        raise ValueError("SHUFFLE_TARGET_INVALID")
    atoms: list[TaskAtom] = []
    factors: list[TaskFactor] = []
    clamps: list[str] = []
    state: dict[tuple[str, int], str] = {}
    for position, entity in enumerate(entities):
        atom = _atom(f"{question.question_id}:t0:{entity}:{position}")
        atoms.append(atom)
        clamps.append(atom.atom_id)
        state[(entity.lower(), position)] = atom.atom_id
    for step, pair in enumerate(swaps, 1):
        left, right = (item.lower() for item in pair)
        next_state: dict[tuple[str, int], str] = {}
        for (entity, pos), prior in state.items():
            new_pos = next(
                pos0
                for (entity0, pos0) in state
                if entity0 == (right if entity == left else left if entity == right else entity)
            )
            atom = _atom(f"{question.question_id}:t{step}:{entity}:{new_pos}")
            atoms.append(atom)
            next_state[(entity, new_pos)] = atom.atom_id
            factors.append(
                TaskFactor(
                    f"swap-{step}-{entity}",
                    (prior,),
                    atom.atom_id,
                    "swap" if entity in {left, right} else "persistence",
                )
            )
        state = next_state
    candidates: list[str] = []
    for choice in question.answer_choices:
        atom = _atom(f"{question.question_id}:choice:{choice}")
        atoms.append(atom)
        candidates.append(atom.atom_id)
        position = (
            entities.index(choice)
            if choice in entities
            else int(choice) - 1
            if choice.isdigit()
            else -1
        )
        source = state.get((wanted, position))
        if source:
            factors.append(TaskFactor(f"answer-{choice}", (source,), atom.atom_id, "choice_true"))
    return _graph(
        question,
        atoms,
        factors,
        clamps,
        candidates,
        [CompilerEvent("parse", "chronological_swaps")],
    )


def _logic(question: BenchmarkQuestion, operations: frozenset[str], policy) -> CompiledTaskGraph:
    if "candidate_violation" not in operations:
        return _graph(question, [], [], [], [], [CompilerEvent("knowledge", "missing")])
    statements = re.findall(r"Constraint:\s*([^\.]+)", question.raw_text, re.IGNORECASE)
    choices = re.findall(r"([A-Z])=([^;\.]+)", question.raw_text)
    if not statements or not choices:
        raise ValueError("LOGIC_TEXT_INVALID")
    if not has(policy, "joint_constraint_satisfaction"):
        return _graph(
            question, [], [], [], [], [CompilerEvent("policy", "joint_constraints_missing")]
        )
    atoms: list[TaskAtom] = []
    factors: list[TaskFactor] = []
    clamps: list[str] = []
    candidates: list[str] = []
    for label, ordering in choices:
        candidate = _atom(f"{question.question_id}:choice:{label}")
        atoms.append(candidate)
        candidates.append(candidate.atom_id)
        satisfied: list[str] = []
        for index, statement in enumerate(statements):
            atom = _atom(f"{question.question_id}:{label}:constraint:{index}")
            atoms.append(atom)
            satisfied.append(atom.atom_id)
            # The factor receives a compiler-derived constraint fact, never a gold answer.
            fact = _atom(f"{question.question_id}:{label}:fact:{index}")
            atoms.append(fact)
            clamps.append(fact.atom_id if _satisfies(ordering, statement) else f"!{fact.atom_id}")
            factors.append(
                TaskFactor(f"constraint-{label}-{index}", (fact.atom_id,), atom.atom_id, "identity")
            )
        factors.append(
            TaskFactor(f"answer-{label}", tuple(satisfied), candidate.atom_id, "all_true")
        )
    return _graph(
        question,
        atoms,
        factors,
        clamps,
        candidates,
        [CompilerEvent("parse", "ordering_constraints")],
    )


def _satisfies(ordering: str, statement: str) -> bool:
    items = [item.strip().lower() for item in ordering.split(",")]
    words = statement.lower().split()
    if len(words) < 3:
        return False
    left, relation, right = words[0], words[1], words[-1]
    if left not in items or right not in items:
        return False
    if relation == "before":
        return items.index(left) < items.index(right)
    if relation == "after":
        return items.index(left) > items.index(right)
    if relation == "adjacent":
        return abs(items.index(left) - items.index(right)) == 1
    return False


def compile_question(question: BenchmarkQuestion, bodies, policy) -> CompiledTaskGraph:
    if policy is not None and policy.family != question.family:
        raise ValueError("POLICY_REALITY_MISMATCH")
    operations = operations_for(bodies, question.family)
    if question.family == "boolean":
        return _boolean(question, operations, policy)
    if question.family == "shuffle":
        return _shuffle(question, operations, policy)
    if question.family == "logic":
        return _logic(question, operations, policy)
    raise ValueError("QUESTION_FAMILY_UNKNOWN")
