"""Public frozen values for the F6 natural-conversation boundary."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

ACTS = ("greeting", "farewell", "thanks", "wellbeing", "identity", "capabilities", "reality", "assertion", "uncertain", "question", "rule", "correction", "retraction", "preference", "clear", "explanation", "help", "confirm", "cancel", "unsupported")
OPERATIONS = ("none", "put_fact", "put_rule", "query", "correct", "retract", "preference", "clear", "identity", "capabilities", "reality", "explain", "confirm", "cancel")
SCOPES = ("discourse", "secondary", "weight", "request")
POLARITIES = (None, "positive", "negative")
MODALITIES = ("asserted", "question", "uncertain", "hypothetical", "quoted", "instructional")


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int
    role: str

    def text(self, source: str) -> str:
        return source[self.start:self.end]


@dataclass(frozen=True, slots=True)
class Action:
    action_id: str
    act: str
    operation: str
    scope: str
    polarity: str | None
    modality: str
    spans: tuple[Span, ...] = ()
    reference_ids: tuple[str, ...] = ()
    style: str | None = None

    def as_dict(self) -> dict[str, Any]:
        value = asdict(self); value["spans"] = [asdict(span) for span in self.spans]; return value


@dataclass(frozen=True, slots=True)
class Proposal:
    turn_id: str
    actions: tuple[Action, ...]
    model_certificate: dict[str, Any]
    confidence: float
    margin: float

    def as_dict(self) -> dict[str, Any]:
        return {"proposal_revision": "natural-proposal/1", "turn_id": self.turn_id, "actions": [item.as_dict() for item in self.actions], "model_certificate": self.model_certificate, "confidence": self.confidence, "margin": self.margin}


def validate_action(action: Action, source: str) -> None:
    if action.act not in ACTS or action.operation not in OPERATIONS or action.scope not in SCOPES or action.polarity not in POLARITIES or action.modality not in MODALITIES:
        raise ValueError("ACTION_SCHEMA_INVALID")
    for span in action.spans:
        if not 0 <= span.start < span.end <= len(source) or not span.text(source).strip(): raise ValueError("SOURCE_SPAN_INVALID")


def validate_turn(turn: dict[str, Any]) -> None:
    required = {"turn_revision", "turn_id", "tenant_id", "reality_id", "session_id", "text"}; allowed = required | {"expected_generation", "mode"}
    if set(turn) - allowed or not required <= set(turn) or turn["turn_revision"] != "natural-conversation/1": raise ValueError("TURN_DOCUMENT_INVALID")
    if not all(isinstance(turn[key], str) and turn[key] for key in required - {"turn_revision"}): raise ValueError("TURN_DOCUMENT_INVALID")
    if len(turn["text"]) > 4096 or any(ord(char) < 32 and char not in "\t\n" for char in turn["text"]): raise ValueError("TURN_TEXT_INVALID")
    if turn.get("mode", "natural") not in {"natural", "controlled"}: raise ValueError("TURN_MODE_INVALID")
