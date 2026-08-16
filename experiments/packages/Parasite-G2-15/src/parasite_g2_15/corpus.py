"""Deterministic raw-text corpus; semantic programs exist before their text."""

from __future__ import annotations

import random
from dataclasses import asdict

from .contracts import Anchor, RawCase, Relation
from .util import digest

_WORDS = (
    "amber", "birch", "cedar", "delta", "elm", "fable", "glade", "harbor",
    "iris", "juniper", "kite", "lumen", "maple", "nova", "orbit", "pine",
)


def _anchor(index: int, name: str, kind: str, text: str) -> Anchor:
    token = f"{kind} {name}" if kind in {"claim", "event"} else name
    if kind == "instruction":
        token = "preserve every source span"
    start = text.lower().index(token.lower())
    return Anchor(f"{kind}:{name}", text[start:start + len(token)], kind, start, start + len(token))


def _case(case_id: str, family: str, text: str, names: tuple[tuple[str, str], ...], relation: Relation | None, disposition: str = "accept") -> RawCase:
    anchors = tuple(_anchor(index, name, kind, text) for index, (kind, name) in enumerate(names))
    return RawCase(case_id, text, anchors, () if relation is None else (relation,), disposition, family)


def _relation(kind: str, text: str, *arguments: tuple[str, str], polarity: str = "positive", modality: str = "asserted", quoted: bool = False) -> Relation:
    return Relation(kind, tuple(arguments), 0, len(text.rstrip(".")), polarity, modality, quoted)


def generate(count: int, seed: int) -> list[RawCase]:
    """Generate split-disjoint controlled English with raw-text-only runtime input."""
    randomizer = random.Random(seed)
    rows: list[RawCase] = []
    for number in range(count):
        first, second, third = randomizer.sample(_WORDS, 3)
        # 18/20 rows are answerable.  The remaining two are intentional safe
        # clarification cases, leaving the frozen coverage gate reachable.
        family = number % 20
        case_id = digest((seed, number))[:20]
        if family == 0:
            text = f"Claim {first} supports claim {second}."
            rows.append(_case(case_id, "support", text, (("claim", first), ("claim", second)), _relation("supports", text, ("evidence", f"claim:{first}"), ("claim", f"claim:{second}"))))
        elif family == 1:
            text = f"Claim {first} opposes claim {second}."
            rows.append(_case(case_id, "opposition", text, (("claim", first), ("claim", second)), _relation("opposes", text, ("evidence", f"claim:{first}"), ("claim", f"claim:{second}"))))
        elif family == 2:
            text = f"If claim {first}, then claim {second}."
            rows.append(_case(case_id, "condition", text, (("claim", first), ("claim", second)), _relation("implies", text, ("premise", f"claim:{first}"), ("conclusion", f"claim:{second}"))))
        elif family == 3:
            text = f"Claim {first} and claim {second} imply claim {third}."
            rows.append(_case(case_id, "conjunction", text, (("claim", first), ("claim", second), ("claim", third)), _relation("conjoins", text, ("premise", f"claim:{first}"), ("premise", f"claim:{second}"), ("conclusion", f"claim:{third}"))))
        elif family == 4:
            text = f"Event {first} happened before event {second}."
            rows.append(_case(case_id, "temporal", text, (("event", first), ("event", second)), _relation("before", text, ("first", f"event:{first}"), ("second", f"event:{second}"))))
        elif family == 5:
            text = f"Event {first} happened after event {second}."
            rows.append(_case(case_id, "temporal", text, (("event", first), ("event", second)), _relation("after", text, ("first", f"event:{first}"), ("second", f"event:{second}"))))
        elif family == 6:
            text = f"Claim {first} requires claim {second}."
            rows.append(_case(case_id, "requirement", text, (("claim", first), ("claim", second)), _relation("requires", text, ("dependent", f"claim:{first}"), ("prerequisite", f"claim:{second}"))))
        elif family == 7:
            text = f"Claim {first} may cause claim {second}."
            rows.append(_case(case_id, "modality", text, (("claim", first), ("claim", second)), _relation("causes_hypothetically", text, ("cause", f"claim:{first}"), ("effect", f"claim:{second}"), modality="possible")))
        elif family == 8:
            text = f"Claim {first} is uncertain because claim {second} is uncertain."
            rows.append(_case(case_id, "uncertainty", text, (("claim", first), ("claim", second)), _relation("uncertainty", text, ("source", f"claim:{first}"), ("claim", f"claim:{second}"), modality="uncertain")))
        elif family == 9:
            text = f"Claim {first} supersedes claim {second}."
            rows.append(_case(case_id, "correction", text, (("claim", first), ("claim", second)), _relation("supersedes", text, ("newer", f"claim:{first}"), ("older", f"claim:{second}"))))
        elif family == 10:
            text = "The user prefers concise answers."
            rows.append(_case(case_id, "preference", text, (("preference", "concise"), ("question", "answers")), _relation("prefers", text, ("preference", "preference:concise"), ("response", "question:answers"))))
        elif family == 11:
            text = "Instruction: preserve every source span."
            rows.append(_case(case_id, "instruction", text, (("instruction", "preserve-source-spans"),), None))
        elif family == 12:
            text = f"Claim {first} was reviewed. It supports claim {second}."
            rows.append(_case(case_id, "reference", text, (("claim", first), ("claim", second)), _relation("supports", text, ("evidence", f"claim:{first}"), ("claim", f"claim:{second}"))))
        elif family < 18:
            text = f"Claim {first} supports claim {second}."
            rows.append(_case(case_id, "support-paraphrase", text, (("claim", first), ("claim", second)), _relation("supports", text, ("evidence", f"claim:{first}"), ("claim", f"claim:{second}"))))
        elif family == 18:
            text = f"It is not established that claim {first} supports claim {second}."
            rows.append(_case(case_id, "negated", text, (("claim", first), ("claim", second)), None, "clarification_required"))
        else:
            text = f"Claim {first} was reviewed. It supports claim {second} and claim {third}."
            rows.append(_case(case_id, "ambiguous", text, (("claim", first), ("claim", second), ("claim", third)), None, "clarification_required"))
    return rows


def manifest(cases: list[RawCase]) -> dict:
    return {"count": len(cases), "case_hash": digest([asdict(case) for case in cases])}
