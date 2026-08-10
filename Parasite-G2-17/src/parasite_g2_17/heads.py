from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HeadResult:
    name: str
    proposals: tuple[dict, ...]
    confidence: float


HEADS = ("content", "operator", "role", "context", "identity")


class ElementHeads:
    """Deterministic proposal writers behind a shared-state interface.

    G2.17 freezes this small interface so learned heads can replace the
    proposal functions without changing the Mumbrane or verifier contracts.
    """

    parameter_count = 0

    def propose(self, text: str, anchors: tuple, relations: tuple) -> tuple[HeadResult, ...]:
        context = tuple({"value": relation.polarity, "start": relation.start, "end": relation.end} for relation in relations)
        context += tuple({"value": relation.modality, "start": relation.start, "end": relation.end} for relation in relations)
        role = tuple({"value": role, "start": relation.start, "end": relation.end, "dependencies": (endpoint,)} for relation in relations for role, endpoint in relation.ports)
        return (
            HeadResult("content", tuple({"value": anchor.kind, "start": anchor.start, "end": anchor.end} for anchor in anchors), 1.0),
            HeadResult("operator", tuple({"value": relation.operator, "start": relation.start, "end": relation.end} for relation in relations), 1.0),
            HeadResult("role", role, 1.0),
            HeadResult("context", context, 1.0),
            HeadResult("identity", ({"value": "unique", "start": 0, "end": len(text)},), 1.0),
        )
