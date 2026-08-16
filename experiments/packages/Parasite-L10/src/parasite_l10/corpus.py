from __future__ import annotations

import random

from .contracts import BenchmarkQuestion, digest


def _boolean(depth: int, seed: int) -> tuple[str, tuple[str, ...]]:
    rng = random.Random(seed)
    expression = "true" if rng.randrange(2) else "false"
    for index in range(depth):
        if index % 3 == 0:
            expression = f"not ({expression})"
        elif index % 3 == 1:
            expression = f"({expression} and {'true' if rng.randrange(2) else 'false'})"
        else:
            expression = f"({expression} or {'true' if rng.randrange(2) else 'false'})"
    return f"Boolean expression: {expression}. Choices: true | false.", ("true", "false")


def _shuffle(depth: int, seed: int) -> tuple[str, tuple[str, ...]]:
    rng = random.Random(seed)
    entities = [f"item{index}" for index in range(max(3, min(8, depth // 2 + 3)))]
    swaps = []
    for _ in range(depth):
        left, right = rng.sample(entities, 2)
        swaps.append(f"Swap {left} with {right}.")
    target = rng.choice(entities)
    return (
        f"Initial order: {', '.join(entities)}. {' '.join(swaps)} Question: where is {target}? Choices: {' | '.join(str(index + 1) for index in range(len(entities)))}.",
        tuple(str(index + 1) for index in range(len(entities))),
    )


def _logic(depth: int, seed: int) -> tuple[str, tuple[str, ...]]:
    rng = random.Random(seed)
    items = [f"o{index}" for index in range(max(3, min(8, depth // 2 + 3)))]
    true_order = items[:]
    rng.shuffle(true_order)
    constraints = []
    for index in range(depth):
        left, right = rng.sample(items, 2)
        if index % 3 == 0:
            if true_order.index(left) > true_order.index(right):
                left, right = right, left
            relation = "before"
        elif index % 3 == 1:
            if true_order.index(left) < true_order.index(right):
                left, right = right, left
            relation = "after"
        else:
            base = rng.randrange(len(items) - 1)
            left, right = true_order[base], true_order[base + 1]
            relation = "adjacent"
        constraints.append(f"Constraint: {left} {relation} {right}.")

    def violates_first(candidate: list[str]) -> bool:
        words = constraints[0].removeprefix("Constraint: ").removesuffix(".").lower().split()
        left, relation, right = words[0], words[1], words[-1]
        if relation == "before":
            return candidate.index(left) >= candidate.index(right)
        if relation == "after":
            return candidate.index(left) <= candidate.index(right)
        return abs(candidate.index(left) - candidate.index(right)) != 1

    options = [true_order]
    while len(options) < 4:
        candidate = true_order[:]
        rng.shuffle(candidate)
        if candidate != true_order and candidate not in options and violates_first(candidate):
            options.append(candidate)
    choices = "; ".join(
        f"{chr(65 + index)}={','.join(order)}" for index, order in enumerate(options)
    )
    return f"{' '.join(constraints)} Choices: {choices}.", tuple(
        chr(65 + index) for index in range(len(options))
    )


def build_cases(
    count_per_depth: int, manifest_hash: str, *, seed: int, prefix: str
) -> list[BenchmarkQuestion]:
    makers = {"boolean": _boolean, "shuffle": _shuffle, "logic": _logic}
    rows = []
    for family, maker in makers.items():
        for depth in range(1, 21):
            for offset in range(count_per_depth):
                text, choices = maker(depth, seed + len(rows) * 7919 + offset)
                case_id = digest(
                    {
                        "prefix": prefix,
                        "family": family,
                        "depth": depth,
                        "offset": offset,
                        "text": text,
                    }
                )[:24]
                rows.append(BenchmarkQuestion(case_id, family, text, choices, manifest_hash, None))
    return rows


def to_row(question: BenchmarkQuestion) -> dict:
    return {
        "question_id": question.question_id,
        "family": question.family,
        "raw_text": question.raw_text,
        "answer_choices": question.answer_choices,
        "knowledge_manifest_hash": question.knowledge_manifest_hash,
        "policy_hash": question.policy_hash,
    }


def from_row(row: dict) -> BenchmarkQuestion:
    return BenchmarkQuestion(
        row["question_id"],
        row["family"],
        row["raw_text"],
        tuple(row["answer_choices"]),
        row["knowledge_manifest_hash"],
        row.get("policy_hash"),
    )
