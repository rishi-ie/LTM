from __future__ import annotations

import random
from dataclasses import asdict

from .contracts import Anchor, RawCase, Relation
from .util import digest

WORDS = ("amber", "birch", "cedar", "delta", "elm", "fable", "glade", "harbor", "iris", "juniper", "kite", "lumen", "maple", "nova", "orbit", "pine")


def _anchor(text: str, kind: str, value: str, identifier: int, occurrence: int = 0) -> Anchor:
    token = f"{kind} {value}" if kind in {"claim", "event"} else value
    start = 0
    for index in range(occurrence + 1):
        start = text.lower().index(token.lower(), start)
        if index < occurrence:
            start += len(token)
    return Anchor(f"{kind}:{value}:{identifier}", text[start:start + len(token)], kind, start, start + len(token))


def _case(number: int, seed: int) -> RawCase:
    rng = random.Random(int(digest((seed, number))[:16], 16))
    a, b, c = rng.sample(WORDS, 3); family = number % 20; case_id = digest((seed, number))[:20]
    if family == 0:
        text, pairs, op, ports = f"Claim {a} supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))
    elif family == 1:
        text, pairs, op, ports = f"Claim {a} opposes claim {b}.", (("claim", a), ("claim", b)), "opposes", (("evidence", 0), ("claim", 1))
    elif family == 2:
        text, pairs, op, ports = f"If claim {a}, then claim {b}.", (("claim", a), ("claim", b)), "implies", (("premise", 0), ("conclusion", 1))
    elif family == 3:
        text, pairs, op, ports = f"Claim {a} and claim {b} imply claim {c}.", (("claim", a), ("claim", b), ("claim", c)), "conjoins", (("premise", 0), ("premise", 1), ("conclusion", 2))
    elif family in (4, 5):
        direction = "before" if family == 4 else "after"; text, pairs, op, ports = f"Event {a} happened {direction} event {b}.", (("event", a), ("event", b)), direction, (("first", 0), ("second", 1))
    elif family == 6:
        text, pairs, op, ports = f"Claim {a} requires claim {b}.", (("claim", a), ("claim", b)), "requires", (("dependent", 0), ("prerequisite", 1))
    elif family == 7:
        text, pairs, op, ports = f"Claim {a} may cause claim {b}.", (("claim", a), ("claim", b)), "causes_hypothetically", (("cause", 0), ("effect", 1))
    elif family == 8:
        text, pairs, op, ports = f"Claim {a} is uncertain because claim {b} is uncertain.", (("claim", a), ("claim", b)), "uncertainty", (("source", 0), ("claim", 1))
    elif family == 9:
        text, pairs, op, ports = f"Claim {a} supersedes claim {b}.", (("claim", a), ("claim", b)), "supersedes", (("newer", 0), ("older", 1))
    elif family == 10:
        text, pairs, op, ports = "The user prefers concise answers.", (("preference", "concise"), ("question", "answers")), "prefers", (("preference", 0), ("response", 1))
    elif family == 11:
        text, pairs, op, ports = "Instruction: preserve every source span.", (("instruction", "preserve every source span"),), None, ()
    elif family == 12:
        text, pairs, op, ports = f"Claim {a} was reviewed. It supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))
    elif family < 18:
        text, pairs, op, ports = f"Claim {a} supports claim {b}.", (("claim", a), ("claim", b)), "supports", (("evidence", 0), ("claim", 1))
    elif family == 18:
        text, pairs, op, ports = f"It is not established that claim {a} supports claim {b}.", (("claim", a), ("claim", b)), None, ()
    else:
        text, pairs, op, ports = f"Claim {a} was reviewed. It supports claim {b} and claim {c}.", (("claim", a), ("claim", b), ("claim", c)), None, ()
    anchors = tuple(_anchor(text, kind, value, index, sum(before == (kind, value) for before in pairs[:index])) for index, (kind, value) in enumerate(pairs)) if op is not None or family == 11 else ()
    relations = () if op is None else (Relation(op, tuple((role, anchors[index].element_id) for role, index in ports), 0, len(text), modality="possible" if op == "causes_hypothetically" else "uncertain" if op == "uncertainty" else "asserted"),)
    return RawCase(case_id, text, anchors, relations, "accept" if op is not None or family == 11 else "clarification_required", "generated")


def generate(count: int, seed: int) -> list[RawCase]:
    return [_case(index, seed) for index in range(count)]


def manifest(rows: list[RawCase]) -> dict:
    return {"count": len(rows), "semantic_hash": digest([asdict(row) for row in rows])}
