from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    source_id: str
    text: str
    tenant_id: str = "public"
    reality_key: str = "standard-v1"
    scope_key: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    source_class: str = "audited"
    authority: float = 1.0
    media_kind: str = "text/plain"
    source_hash: str = ""


@dataclass(frozen=True, slots=True)
class SemanticSpan:
    start: int
    end: int
    text: str
    kind: str
    polarity: str = "positive"
    modality: str = "asserted"
    confidence: float = 1.0


@dataclass(frozen=True, slots=True)
class MathSemanticBody:
    body_id: str
    relation: str
    left: Any
    right: Any
    direction_policy: str
    source_span: SemanticSpan
    source_hash: str
    reality_key: str
    scope_key: str
    valid_from: int | None
    valid_to: int | None
    source_class: str
    authority: float


@dataclass(frozen=True, slots=True)
class PromptCompilation:
    request_id: str
    source_expression: Any | None
    goal_expression: Any | None
    assumptions: tuple[Any, ...]
    reality_key: str
    scope_key: str
    maximum_steps: int
    disposition: str
    failure_codes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PolicyCompilation:
    policy_text: str
    clauses: tuple[str, ...]
    instructions: tuple[tuple[str, Any], ...]
    canonical_text: str | None
    policy: Any | None
    confidence: tuple[float, ...]
    margins: tuple[float, ...]
    disposition: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class CompilationTransaction:
    source: SourceEnvelope
    body: MathSemanticBody
    program: Any
    semantic_hash: str
    artifact_hash: str
    archive_hash: str
    trace: tuple[dict[str, Any], ...]


@dataclass(frozen=True, slots=True)
class CompilationResult:
    disposition: str
    transaction: CompilationTransaction | None
    failures: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GenerationManifest:
    generation: int
    parent_generation: int | None
    substrate_sha256: str
    artifact_sha256: str
    archive_sha256: str
    compiler_revision: str
    model_manifest_sha256: str
    code_manifest_sha256: str
    committed: bool
