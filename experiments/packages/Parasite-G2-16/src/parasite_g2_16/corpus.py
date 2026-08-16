"""Semantic-first generated corpus for the exact element contracts."""
from __future__ import annotations

import random
from dataclasses import asdict

from .contracts import Anchor, RawCase, Relation
from .util import digest

WORDS = ("amber", "birch", "cedar", "delta", "elm", "fable", "glade", "harbor", "iris", "juniper", "kite", "lumen", "maple", "nova", "orbit", "pine")


def _span(text: str, token: str, start: int = 0) -> tuple[int, int]:
    point = text.lower().index(token.lower(), start)
    return point, point + len(token)


def _anchor(text: str, kind: str, value: str, identifier: int, occurrence: int = 0) -> Anchor:
    token = f"{kind} {value}" if kind in {"claim", "event"} else value
    start = 0
    for _ in range(occurrence + 1):
        start = text.lower().index(token.lower(), start)
        if _ < occurrence:
            start += len(token)
    return Anchor(f"{kind}:{value}:{identifier}", text[start:start + len(token)], kind, start, start + len(token))


def _case(case_id: str, family: str, text: str, pairs: tuple[tuple[str, str], ...], operator: str | None, ports: tuple[tuple[str, int], ...] = (), disposition: str = "accept", **context: str) -> RawCase:
    # Element identifiers are stable by ordered mention, including when the
    # same lexical value occurs more than once.
    anchors = () if disposition != "accept" else tuple(_anchor(text, kind, value, index, sum(1 for before in pairs[:index] if before == (kind, value))) for index, (kind, value) in enumerate(pairs))
    relation = () if operator is None else (Relation(operator, tuple((role, anchors[index].element_id) for role, index in ports), 0, len(text), **context),)
    return RawCase(case_id, text, anchors, relation, disposition, family)


def generate(count: int, seed: int) -> list[RawCase]:
    rng = random.Random(seed)
    rows: list[RawCase] = []
    for number in range(count):
        a, b, c = rng.sample(WORDS, 3)
        family = number % 20
        cid = digest((seed, number))[:20]
        if family == 0:
            rows.append(_case(cid, "support", f"Claim {a} supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))))
        elif family == 1:
            rows.append(_case(cid, "opposition", f"Claim {a} opposes claim {b}.", (("claim", a), ("claim", b)), "opposes", (("evidence", 0), ("claim", 1))))
        elif family == 2:
            rows.append(_case(cid, "condition", f"If claim {a}, then claim {b}.", (("claim", a), ("claim", b)), "implies", (("premise", 0), ("conclusion", 1))))
        elif family == 3:
            rows.append(_case(cid, "conjunction", f"Claim {a} and claim {b} imply claim {c}.", (("claim", a), ("claim", b), ("claim", c)), "conjoins", (("premise", 0), ("premise", 1), ("conclusion", 2))))
        elif family == 4:
            rows.append(_case(cid, "temporal", f"Event {a} happened before event {b}.", (("event", a), ("event", b)), "before", (("first", 0), ("second", 1))))
        elif family == 5:
            rows.append(_case(cid, "temporal", f"Event {a} happened after event {b}.", (("event", a), ("event", b)), "after", (("first", 0), ("second", 1))))
        elif family == 6:
            rows.append(_case(cid, "requirement", f"Claim {a} requires claim {b}.", (("claim", a), ("claim", b)), "requires", (("dependent", 0), ("prerequisite", 1))))
        elif family == 7:
            rows.append(_case(cid, "modality", f"Claim {a} may cause claim {b}.", (("claim", a), ("claim", b)), "causes_hypothetically", (("cause", 0), ("effect", 1)), modality="possible"))
        elif family == 8:
            rows.append(_case(cid, "uncertainty", f"Claim {a} is uncertain because claim {b} is uncertain.", (("claim", a), ("claim", b)), "uncertainty", (("source", 0), ("claim", 1)), modality="uncertain"))
        elif family == 9:
            rows.append(_case(cid, "correction", f"Claim {a} supersedes claim {b}.", (("claim", a), ("claim", b)), "supersedes", (("newer", 0), ("older", 1))))
        elif family == 10:
            rows.append(_case(cid, "preference", "The user prefers concise answers.", (("preference", "concise"), ("question", "answers")), "prefers", (("preference", 0), ("response", 1))))
        elif family == 11:
            rows.append(_case(cid, "instruction", "Instruction: preserve every source span.", (("instruction", "preserve every source span"),), None))
        elif family == 12:
            rows.append(_case(cid, "reference", f"Claim {a} was reviewed. It supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))))
        elif family < 18:
            rows.append(_case(cid, "support-paraphrase", f"Claim {a} supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))))
        elif family == 18:
            rows.append(_case(cid, "negated", f"It is not established that claim {a} supports claim {b}.", (("claim", a), ("claim", b)), None, disposition="clarification_required"))
        else:
            rows.append(_case(cid, "ambiguous", f"Claim {a} was reviewed. It supports claim {b} and claim {c}.", (("claim", a), ("claim", b), ("claim", c)), None, disposition="clarification_required"))
    return rows


def manifest(rows: list[RawCase]) -> dict:
    return {"count": len(rows), "semantic_hash": digest([asdict(row) for row in rows])}
