"""Deterministic pre-qualification data and blind-panel I/O for SBQ-1."""

from __future__ import annotations

import json
import random
from pathlib import Path

from .contracts import SBQCase, SBQControl


def generated_cases(count: int, seed: int, prefix: str) -> tuple[SBQCase, ...]:
    if count % 4:
        raise ValueError("SBQ_BALANCE_REQUIRED")
    rng = random.Random(seed)
    questions = {
        "same_meaning": ("Do these express the same fact?", "Are these statements equivalent?"),
        "entails": ("Does the first statement entail the second?", "Is the second guaranteed?"),
        "contradicts": ("Do these statements contradict?", "Can both statements be true?"),
        "unrelated": ("Are these statements logically related?", "Does one establish the other?"),
    }
    rows = []
    per_relation = count // 4
    for relation, relation_questions in questions.items():
        for index in range(per_relation):
            serial = seed * 10000 + index % 100
            name, item = f"Person{serial}", f"object{serial}"
            if relation == "same_meaning":
                left = f"{name} purchased the {item}."
                right = f"The {item} was bought by {name}."
            elif relation == "entails":
                number = 2 + index % 8
                left = f"{name} owns {number} {item}s."
                right = f"{name} owns at least one {item}."
            elif relation == "contradicts":
                left = f"The {item} is active."
                right = f"The {item} is not active."
            else:
                left = f"{name} repaired the {item}."
                right = f"River{serial} is {3 + index % 20} kilometres long."
            case_id = f"{prefix}-{relation}-{index:04d}"
            rows.append(SBQCase(
                case_id, f"direct_{relation}",
                ((f"{case_id}-a", left, f"{case_id}-ga"),
                 (f"{case_id}-b", right, f"{case_id}-gb")),
                left, right, rng.choice(relation_questions), relation, "answer",
            ))
    rng.shuffle(rows)
    return tuple(rows)


def training_cases() -> tuple[SBQCase, ...]:
    return generated_cases(3200, 101, "train")


def calibration_cases() -> tuple[SBQCase, ...]:
    return generated_cases(800, 202, "cal")


def load_panel(path: str | Path) -> tuple[SBQCase, ...]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise TypeError("SBQ_PANEL_SCHEMA_INVALID")
    rows = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {
            "case_id", "category", "sources", "subject_text", "object_text", "question",
            "expected_relation", "expected_disposition", "controls",
        }:
            raise ValueError("SBQ_PANEL_SCHEMA_INVALID")
        controls = tuple(SBQControl(
            str(control["control_id"]), str(control["kind"]),
            tuple((str(row["source_id"]), str(row["text"]), str(row["source_group"])) for row in control["sources"]),
            str(control["subject_text"]), str(control["object_text"]), str(control["question"]),
            str(control["expected_relation"]), str(control["expected_disposition"]),
        ) for control in item["controls"])
        rows.append(SBQCase(
            str(item["case_id"]), str(item["category"]),
            tuple((str(row["source_id"]), str(row["text"]), str(row["source_group"])) for row in item["sources"]),
            str(item["subject_text"]), str(item["object_text"]), str(item["question"]),
            str(item["expected_relation"]), str(item["expected_disposition"]),
            controls,
        ))
    if len(rows) != 400 or len({item.case_id for item in rows}) != 400:
        raise ValueError("SBQ_PANEL_COUNT_INVALID")
    expected = {
        "direct_entailment": 80, "direct_contradiction": 80, "direction_reversal": 60,
        "transitive_entailment": 60, "missing_premise": 60, "conflict_distractor": 60,
    }
    actual = {key: sum(item.category == key for item in rows) for key in expected}
    if actual != expected:
        raise ValueError(f"SBQ_PANEL_COMPOSITION_INVALID:{actual}")
    if any(item.expected_relation not in {"same_meaning", "entails", "contradicts", "unrelated"} for item in rows):
        raise ValueError("SBQ_PANEL_RELATION_INVALID")
    required_controls = {
        "reverse", "negation", "remove_decisive", "replace_contradiction", "paraphrase",
        "remove_direct", "remove_middle",
    }
    observed = {control.kind for item in rows for control in item.controls}
    if not required_controls <= observed:
        raise ValueError(f"SBQ_PANEL_CONTROLS_INCOMPLETE:{sorted(required_controls-observed)}")
    return tuple(rows)
