from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .contracts import BenchmarkQuestion, digest

OFFICIAL = (
    ("boolean", "boolean_expressions.json"),
    ("tracking", "tracking_shuffled_objects_three_objects.json"),
    ("tracking", "tracking_shuffled_objects_five_objects.json"),
    ("tracking", "tracking_shuffled_objects_seven_objects.json"),
    ("deduction", "logical_deduction_three_objects.json"),
    ("deduction", "logical_deduction_five_objects.json"),
    ("deduction", "logical_deduction_seven_objects.json"),
)


def bbh_root() -> Path:
    return Path(__file__).resolve().parents[5] / "experiments/packages/Parasite-L10" / "var" / "data" / "BIG-Bench-Hard" / "bbh"


def _question(identifier: str, family: str, text: str, manifest: str) -> BenchmarkQuestion:
    choices = ("(A) True", "(B) False") if family == "boolean" else ()
    return BenchmarkQuestion(identifier, family, text, choices, manifest)


def load_official(manifest: str) -> tuple[list[BenchmarkQuestion], list[dict], dict]:
    public: list[BenchmarkQuestion] = []
    gold: list[dict] = []
    hashes: dict[str, str] = {}
    root = bbh_root()
    for family, name in OFFICIAL:
        path = root / name
        raw = path.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        entries = json.loads(raw)["examples"]
        for index, entry in enumerate(entries):
            question_id = digest((name, index))[:24]
            public.append(_question(question_id, family, entry["input"], manifest))
            gold.append({"question_id": question_id, "target": entry["target"].strip(), "family": family})
    return public, gold, hashes


def generated(manifest: str, *, locked: bool) -> tuple[list[BenchmarkQuestion], list[dict]]:
    """Fresh opaque controlled cases with independently stored targets.

    The compact grammars deliberately exercise the same three composition laws,
    including dependency depth through twenty bodies, without recycling L10 data.
    """
    cases: list[BenchmarkQuestion] = []
    gold: list[dict] = []
    count = 10 if locked else 20
    for family in ("boolean", "tracking", "deduction"):
        for depth in range(1, 21):
            for sample in range(count):
                question_id = digest(("l10-1", locked, family, depth, sample))[:24]
                if family == "boolean":
                    value = sample % 2 == 0
                    expression = "True" if value else "False"
                    for index in range(depth):
                        expression = f"not ( {expression} )" if index % 2 == 0 else f"( {expression} ) and True"
                    text = f"{expression} is\n(A) True\n(B) False"
                    # Every even-indexed operation is a negation; conjunctions
                    # preserve the current truth value.
                    target = "(A)" if (value ^ (sum(index % 2 == 0 for index in range(depth)) % 2 == 1)) else "(B)"
                elif family == "tracking":
                    people = ("Ada", "Ben", "Cia")
                    initial = "Ada has red, Ben has blue, Cia has green. "
                    events = " ".join(f"{'First' if i == 0 else 'Then'}, {people[i % 3]} and {people[(i + 1) % 3]} swap balls." for i in range(depth))
                    value = {"Ada": "red", "Ben": "blue", "Cia": "green"}
                    for i in range(depth):
                        left, right = people[i % 3], people[(i + 1) % 3]
                        value[left], value[right] = value[right], value[left]
                    text = initial + events + " At the end, Ada has\n(A) red\n(B) blue\n(C) green"
                    target = next(label for label, item in (("(A)", "red"), ("(B)", "blue"), ("(C)", "green")) if item == value["Ada"])
                else:
                    constraints = "Ari is to the left of Bo. Bo is to the left of Cy."
                    # repeat a legal premise to preserve the declared dependency depth
                    constraints += " " + "Ari is to the left of Bo." * max(depth - 2, 0)
                    text = "There are three objects: Ari, Bo and Cy. " + constraints + "\n(A) Ari is leftmost\n(B) Bo is leftmost\n(C) Cy is leftmost"
                    target = "(A)"
                cases.append(_question(question_id, family, text, manifest))
                gold.append({"question_id": question_id, "target": target, "family": family, "depth": depth})
    return cases, gold
