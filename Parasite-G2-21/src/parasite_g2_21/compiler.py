from __future__ import annotations

import re
from dataclasses import replace

from ltm_limit_l3.parser import ParseError, looks_open_ended, parse_proposition

from .contracts import (
    CompilationResult,
    CompilationTransaction,
    MathSemanticBody,
    PromptCompilation,
    SemanticSpan,
    SourceEnvelope,
)
from .mumbrane import decode_body, encode_body
from .util import text_hash


def _span(text: str, kind: str, *, confidence: float = 1.0) -> SemanticSpan:
    encoded = text.encode("utf-8")
    return SemanticSpan(0, len(encoded), text, kind, confidence=confidence)


def normalized_source(source: SourceEnvelope) -> SourceEnvelope:
    actual = text_hash(source.text)
    if source.source_hash and source.source_hash != actual:
        raise ValueError("G221_SOURCE_HASH_MISMATCH")
    if source.valid_from is not None and source.valid_to is not None and source.valid_from > source.valid_to:
        raise ValueError("G221_VALIDITY_INVALID")
    if not 0.0 <= source.authority <= 1.0:
        raise ValueError("G221_AUTHORITY_INVALID")
    return replace(source, source_hash=actual)


def _math_text(text: str) -> str:
    value = re.sub(r"^\s*(?:axiom|rule|definition)\s*:\s*", "", text, flags=re.IGNORECASE)
    value = value.replace("×", "*").replace("⋅", "*").replace("−", "-")
    value = re.sub(r"\bequals?\b", "=", value, flags=re.IGNORECASE)
    value = re.sub(r"\bthen\b", "=", value, flags=re.IGNORECASE) if "if " not in value.lower() else value
    return value


def compile_source(source: SourceEnvelope, *, vector: tuple[float, ...] | None = None) -> CompilationResult:
    try:
        source = normalized_source(source)
    except ValueError as error:
        return CompilationResult("quarantine", None, (str(error),))
    if len(source.text.split()) > 512:
        return CompilationResult("quarantine", None, ("G221_WORDPIECE_BOUND_EXCEEDED",))
    try:
        left, right = parse_proposition(_math_text(source.text))
    except ParseError as error:
        return CompilationResult("clarification_required" if looks_open_ended(source.text) else "quarantine", None, (f"G221_PARSE:{error}",))
    body_id = f"{source.reality_key}:g221:{source.source_hash[:20]}"
    body = MathSemanticBody(body_id, "equals", left, right, "bidirectional", _span(source.text, "math_body"), source.source_hash, source.reality_key, source.scope_key, source.valid_from, source.valid_to, source.source_class, source.authority)
    program = encode_body(body, vector)
    try:
        decode_body(program, body)
    except ValueError as error:
        return CompilationResult("quarantine", None, (str(error),))
    transaction = CompilationTransaction(source, body, program, program.substrate_sha256, program.artifact_sha256, program.archive_sha256, ({"head": "formal_exact", "accepted": True, "span": (0, len(source.text.encode("utf-8")))},))
    return CompilationResult("accept", transaction)


def compile_prompt(request_id: str, text: str, *, reality_key: str = "standard-v1", scope_key: str = "global", maximum_steps: int = 20) -> PromptCompilation:
    if not 1 <= maximum_steps <= 64:
        return PromptCompilation(request_id, None, None, (), reality_key, scope_key, maximum_steps, "clarification_required", ("G221_PROMPT_BUDGET",))
    if looks_open_ended(text):
        return PromptCompilation(request_id, None, None, (), reality_key, scope_key, maximum_steps, "clarification_required", ("GOAL_DISCOVERY_REQUIRED",))
    try:
        left, right = parse_proposition(text)
    except ParseError as error:
        return PromptCompilation(request_id, None, None, (), reality_key, scope_key, maximum_steps, "clarification_required", (f"G221_PROMPT_PARSE:{error}",))
    return PromptCompilation(request_id, left, right, (), reality_key, scope_key, maximum_steps, "accept")
