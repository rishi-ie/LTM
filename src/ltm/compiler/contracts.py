"""Versioned contracts for the Root-conditioned compiler.

The contracts deliberately separate evidence, decoding, validation, and materialization.
Nothing before ``ValidationCertificate`` is authority to mutate active topology.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, is_dataclass
from typing import Any, Protocol

from ltm_r2.schemas import MumbraneProgram


def plain(value: Any) -> Any:
    if is_dataclass(value):
        return plain(asdict(value))
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [plain(item) for item in value]
    return value


def canonical(value: Any) -> str:
    return json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    payload = value if isinstance(value, bytes) else canonical(value).encode()
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    tenant_id: str
    reality_id: str
    source_id: str
    tier: str
    content: bytes
    source_sha256: str
    session_id: str | None = None
    scope_id: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    authority: float = 1.0
    encoding: str = "utf-8"

    def __post_init__(self) -> None:
        if not all((self.tenant_id, self.reality_id, self.source_id, self.scope_id)):
            raise ValueError("SOURCE_IDENTITY_INVALID")
        if self.tier not in {"primary", "weight", "secondary", "request"}:
            raise ValueError("SOURCE_TIER_INVALID")
        if self.tier == "secondary" and self.session_id is None:
            raise ValueError("SOURCE_SESSION_SCOPE_INVALID")
        if self.tier in {"primary", "weight"} and self.session_id is not None:
            raise ValueError("SOURCE_BASE_SCOPE_INVALID")
        if digest(self.content) != self.source_sha256:
            raise ValueError("SOURCE_HASH_MISMATCH")
        if not 0.0 <= self.authority <= 1.0:
            raise ValueError("SOURCE_AUTHORITY_INVALID")
        if self.valid_from is not None and self.valid_to is not None and self.valid_from > self.valid_to:
            raise ValueError("SOURCE_VALIDITY_INVALID")
        self.content.decode(self.encoding, errors="strict")

    @classmethod
    def from_text(cls, *, tenant_id: str, reality_id: str, source_id: str, tier: str,
                  text: str, session_id: str | None = None, scope_id: str = "global",
                  valid_from: int | None = None, valid_to: int | None = None,
                  authority: float = 1.0) -> SourceEnvelope:
        content = text.encode()
        return cls(tenant_id, reality_id, source_id, tier, content, digest(content), session_id,
                   scope_id, valid_from, valid_to, authority)

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding)


@dataclass(frozen=True, slots=True, order=True)
class SourceSegment:
    char_start: int
    char_end: int
    token_start: int
    token_end: int

    def __post_init__(self) -> None:
        if min(self.char_start, self.token_start) < 0 or self.char_end <= self.char_start or self.token_end <= self.token_start:
            raise ValueError("SOURCE_SEGMENT_INVALID")


@dataclass(frozen=True, slots=True)
class SourceGrounding:
    source_id: str
    source_sha256: str
    segments: tuple[SourceSegment, ...]
    text: str
    normalized_text: str
    document_text: str = ""
    sentence: int = 0
    section: int = 0

    def __post_init__(self) -> None:
        if not self.source_id or len(self.source_sha256) != 64 or not self.segments:
            raise ValueError("SOURCE_GROUNDING_INVALID")
        if self.segments != tuple(sorted(set(self.segments))):
            raise ValueError("SOURCE_GROUNDING_ORDER_INVALID")


@dataclass(frozen=True, slots=True)
class AttentionLimits:
    window_wordpieces: int = 448
    overlap_wordpieces: int = 64
    maximum_source_wordpieces: int = 32768
    maximum_span_wordpieces: int = 64
    maximum_span_candidates: int = 256
    maximum_pair_candidates: int = 4096
    maximum_role_candidates: int = 8192
    pair_batch_size: int = 65536
    maximum_decoder_states: int = 100000
    maximum_identity_group: int = 16

    def __post_init__(self) -> None:
        if not 1 <= self.overlap_wordpieces < self.window_wordpieces <= 510:
            raise ValueError("ROOT_ATTENTION_WINDOW_INVALID")
        if min(asdict(self).values()) <= 0:
            raise ValueError("ROOT_RESOURCE_LIMIT_INVALID")


@dataclass(frozen=True, slots=True)
class VectorPolicy:
    """Opt-in policy for total, source-grounded vector compilation."""

    space_id: str = "minilm-content/1"
    dimension: int = 384
    maximum_slots_per_mumbrane: int = 8
    hard_projection: bool = True
    m3_enrichment: str = "best_effort"
    segmentation: str = "sentence-boundary/1"

    def __post_init__(self) -> None:
        if not self.space_id or self.dimension <= 0 or not 1 <= self.maximum_slots_per_mumbrane <= 64:
            raise ValueError("ROOT_VECTOR_POLICY_INVALID")
        if self.m3_enrichment not in {"disabled", "best_effort"}:
            raise ValueError("ROOT_VECTOR_M3_POLICY_INVALID")
        if self.segmentation != "sentence-boundary/1":
            raise ValueError("ROOT_VECTOR_SEGMENTATION_INVALID")


@dataclass(frozen=True, slots=True)
class TypeSpec:
    name: str
    parents: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    unique_by: tuple[str, ...] = ()
    defaults: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class RoleConstraint:
    name: str
    allowed_types: tuple[str, ...]
    minimum: int = 1
    maximum: int = 1

    def __post_init__(self) -> None:
        if not self.name or not self.allowed_types or not 0 <= self.minimum <= self.maximum:
            raise ValueError("ROOT_ROLE_INVALID")


@dataclass(frozen=True, slots=True)
class OperatorSpec:
    name: str
    roles: tuple[RoleConstraint, ...]
    labels: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    acyclic: bool = False
    exclusive_group: str | None = None


@dataclass(frozen=True, slots=True)
class ConstraintSet:
    containment: tuple[tuple[str, str, str], ...] = ()
    mutually_exclusive_types: tuple[tuple[str, ...], ...] = ()
    mutually_exclusive_operators: tuple[tuple[str, ...], ...] = ()
    required_operators: tuple[tuple[str, str], ...] = ()
    identity_compatible: tuple[tuple[str, str], ...] = ()
    unknown_policy: str = "opaque"

    def __post_init__(self) -> None:
        if self.unknown_policy not in {"opaque", "reject", "open"}:
            raise ValueError("ROOT_UNKNOWN_POLICY_INVALID")


@dataclass(frozen=True, slots=True)
class ScorePolicy:
    thresholds: tuple[tuple[str, float], ...]
    margins: tuple[tuple[str, float], ...]
    penalties: tuple[tuple[str, float], ...] = ()

    def threshold(self, family: str) -> float:
        return dict(self.thresholds).get(family, 0.90)

    def margin(self, family: str) -> float:
        return dict(self.margins).get(family, 0.10)

    def penalty(self, name: str) -> float:
        return dict(self.penalties).get(name, 0.0)


@dataclass(frozen=True, slots=True)
class RootIndex:
    revision: str
    profile_id: str
    root_sha256: str
    registry_sha256: str
    checkpoint_sha256: str
    model_manifest_sha256: str
    types: tuple[TypeSpec, ...]
    operators: tuple[OperatorSpec, ...]
    contexts: tuple[str, ...]
    semantic_vectors: tuple[tuple[str, tuple[float, ...]], ...]
    persistence: tuple[tuple[str, tuple[str, ...]], ...]
    constraints: ConstraintSet
    scores: ScorePolicy
    limits: AttentionLimits
    fallback_carriers: tuple[tuple[str, str], ...]
    mumbrane_program: MumbraneProgram
    vector_policy: VectorPolicy | None = None

    def fallback_carrier(self, tier: str) -> str | None:
        return dict(self.fallback_carriers).get(tier)

    @property
    def node_kinds(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.types)

    @property
    def relation_types(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.operators)

    @property
    def context_axes(self) -> tuple[str, ...]:
        return self.contexts

    def type(self, name: str) -> TypeSpec:
        try:
            return next(item for item in self.types if item.name == name)
        except StopIteration as exc:
            raise ValueError(f"ROOT_TYPE_MISSING:{name}") from exc

    def operator(self, name: str) -> OperatorSpec:
        try:
            return next(item for item in self.operators if item.name == name)
        except StopIteration as exc:
            raise ValueError(f"ROOT_OPERATOR_MISSING:{name}") from exc

    def is_type_compatible(self, actual: str, allowed: tuple[str, ...]) -> bool:
        pending = [actual]
        seen = set()
        while pending:
            name = pending.pop()
            if name in allowed:
                return True
            if name not in seen:
                seen.add(name)
                pending.extend(self.type(name).parents)
        return False

    def vector(self, name: str) -> tuple[float, ...]:
        try:
            return dict(self.semantic_vectors)[name]
        except KeyError as exc:
            raise ValueError(f"ROOT_SEMANTIC_VECTOR_MISSING:{name}") from exc

    def persistent_kinds(self, tier: str) -> frozenset[str]:
        return frozenset(dict(self.persistence).get(tier, ()))


CompiledRootAttentionProgram = RootIndex


@dataclass(frozen=True, slots=True)
class TokenEncoding:
    offsets: tuple[tuple[int, int], ...]
    token_ids: tuple[int, ...]
    vectors: Any
    model_sha256: str
    window_count: int


@dataclass(frozen=True, slots=True)
class ScoreBreakdown:
    lexical: float = 0.0
    contextual: float = 0.0
    root_label: float = 0.0
    locality: float = 0.0
    directionality: float = 0.0
    type_compatibility: float = 0.0
    negative: float = 0.0
    raw: float = 0.0
    calibrated: float = 0.0
    threshold: float = 0.0
    margin: float = 0.0
    backend: str = ""
    calibration: str = "uncalibrated"

    def __post_init__(self) -> None:
        values = (self.lexical, self.contextual, self.root_label, self.locality,
                  self.directionality, self.type_compatibility, self.negative,
                  self.raw, self.calibrated, self.threshold, self.margin)
        if any(not math.isfinite(value) for value in values) or not 0 <= self.calibrated <= 1:
            raise ValueError("SCORE_INVALID")

    @property
    def passes(self) -> bool:
        return self.calibrated >= self.threshold and self.margin >= 0


@dataclass(frozen=True, slots=True)
class SpanHypothesis:
    hypothesis_id: str
    grounding: SourceGrounding
    vector: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class TypedSpanHypothesis:
    hypothesis_id: str
    span_id: str
    type_name: str
    score: ScoreBreakdown
    contexts: tuple[tuple[str, str, float], ...] = ()


@dataclass(frozen=True, slots=True)
class EdgeHypothesis:
    hypothesis_id: str
    operator: str
    source_span_id: str
    target_span_id: str
    score: ScoreBreakdown


@dataclass(frozen=True, slots=True)
class RoleHypothesis:
    hypothesis_id: str
    operator_hypothesis_id: str
    span_id: str
    role: str
    score: ScoreBreakdown


@dataclass(frozen=True, slots=True)
class IdentityHypothesis:
    hypothesis_id: str
    left_span_id: str
    right_span_id: str
    score: ScoreBreakdown


@dataclass(frozen=True, slots=True)
class CandidateIR:
    revision: str
    source_sha256: str
    root_sha256: str
    backend_fingerprint: str
    spans: tuple[SpanHypothesis, ...]
    typed_spans: tuple[TypedSpanHypothesis, ...]
    edges: tuple[EdgeHypothesis, ...]
    roles: tuple[RoleHypothesis, ...]
    identities: tuple[IdentityHypothesis, ...]
    opaque_segments: tuple[tuple[int, int], ...] = ()
    ambiguities: tuple[str, ...] = ()
    persistence_intent: str = "none"

    @property
    def fingerprint(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class LatentVectorRef:
    vector_id: str
    space_id: str
    sidecar_sha256: str
    row_index: int
    row_sha256: str
    dimension: int

    def __post_init__(self) -> None:
        if not self.vector_id or not self.space_id or self.row_index < 0 or self.dimension <= 0:
            raise ValueError("LATENT_VECTOR_REFERENCE_INVALID")
        for value in (self.sidecar_sha256, self.row_sha256):
            if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
                raise ValueError("LATENT_VECTOR_HASH_INVALID")


@dataclass(frozen=True, slots=True)
class SoftProjection:
    family: str
    label: str
    score: float
    grounding: tuple[SourceSegment, ...] = ()

    def __post_init__(self) -> None:
        if not self.family or not self.label or not math.isfinite(self.score) or not 0 <= self.score <= 1:
            raise ValueError("LATENT_PROJECTION_INVALID")


@dataclass(frozen=True, slots=True)
class LatentSlot:
    slot_id: str
    grounding: SourceGrounding
    vector: LatentVectorRef
    projections: tuple[SoftProjection, ...] = ()


@dataclass(frozen=True, slots=True)
class LatentMentionCandidate:
    mention_id: str
    grounding: SourceGrounding
    address_vector: LatentVectorRef
    type_candidates: tuple[SoftProjection, ...] = ()

    def __post_init__(self) -> None:
        if not self.mention_id:
            raise ValueError("LATENT_MENTION_INVALID")


@dataclass(frozen=True, slots=True)
class LatentMumbrane:
    revision: str
    mumbrane_id: str
    ordinal: int
    grounding: SourceGrounding
    address_vector: LatentVectorRef
    content_vector: LatentVectorRef
    slots: tuple[LatentSlot, ...]
    mentions: tuple[LatentMentionCandidate, ...]
    controls: tuple[SoftProjection, ...]
    authority: tuple[tuple[str, Any], ...]
    opaque: bool

    def __post_init__(self) -> None:
        if self.revision != "latent-mumbrane/1" or not self.mumbrane_id or self.ordinal < 0 or not self.slots:
            raise ValueError("LATENT_MUMBRANE_INVALID")


@dataclass(frozen=True, slots=True)
class LatentRelationCandidate:
    candidate_id: str
    operator: str
    source_mumbrane_id: str
    source_slot_id: str
    target_mumbrane_id: str
    target_slot_id: str
    score: float
    role_bindings: tuple[tuple[str, str], ...]
    evidence_segments: tuple[SourceSegment, ...] = ()

    def __post_init__(self) -> None:
        if not all((self.candidate_id, self.operator, self.source_mumbrane_id,
                    self.source_slot_id, self.target_mumbrane_id, self.target_slot_id)):
            raise ValueError("LATENT_RELATION_INVALID")
        if not math.isfinite(self.score) or not 0 <= self.score <= 1:
            raise ValueError("LATENT_RELATION_SCORE_INVALID")


@dataclass(frozen=True, slots=True)
class LatentIdentityCandidate:
    candidate_id: str
    left_slot_id: str
    right_slot_id: str
    score: float

    def __post_init__(self) -> None:
        if not all((self.candidate_id, self.left_slot_id, self.right_slot_id)):
            raise ValueError("LATENT_IDENTITY_INVALID")
        if not math.isfinite(self.score) or not 0 <= self.score <= 1:
            raise ValueError("LATENT_IDENTITY_SCORE_INVALID")


@dataclass(frozen=True, slots=True)
class LatentMumbraneBundle:
    revision: str
    source_sha256: str
    root_sha256: str
    encoder_sha256: str
    backend_fingerprint: str
    mumbranes: tuple[LatentMumbrane, ...]
    relations: tuple[LatentRelationCandidate, ...]
    identities: tuple[LatentIdentityCandidate, ...]
    opaque_ranges: tuple[tuple[int, int], ...]
    sidecar_sha256: str
    manifest_sha256: str

    def __post_init__(self) -> None:
        if self.revision != "latent-mumbrane-bundle/1" or not self.mumbranes:
            raise ValueError("LATENT_BUNDLE_INVALID")

    @property
    def fingerprint(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class VectorValidationCertificate:
    revision: str
    source_sha256: str
    root_sha256: str
    bundle_fingerprint: str
    sidecar_sha256: str
    checks: tuple[str, ...]
    valid: bool

    @property
    def fingerprint(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class LatentCompilationArtifact:
    revision: str
    evidence_disposition: str
    source_sha256: str
    root_sha256: str
    compiler_fingerprint: str
    backend_fingerprint: str
    bundle: LatentMumbraneBundle | None
    certificate: VectorValidationCertificate | None
    ledger: EvidenceLedger | None
    symbolic_projection: CompilationArtifact | None = None
    failure_codes: tuple[str, ...] = ()
    sidecar_path: str = ""

    def __post_init__(self) -> None:
        if self.revision != "latent-compilation-artifact/1":
            raise ValueError("LATENT_ARTIFACT_REVISION_INVALID")
        if self.evidence_disposition not in {"compiled", "resource_exhausted", "backend_failure", "quarantined"}:
            raise ValueError("LATENT_ARTIFACT_DISPOSITION_INVALID")

    @property
    def evidence_eligible(self) -> bool:
        return (self.evidence_disposition == "compiled" and self.bundle is not None and
                self.certificate is not None and self.certificate.valid)

    @property
    def activation_eligible(self) -> bool:
        return bool(self.symbolic_projection and self.symbolic_projection.activation_eligible)

    @property
    def symbolic_disposition(self) -> str:
        return self.symbolic_projection.disposition if self.symbolic_projection else "none"


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    stage: str
    subject_id: str
    decision: str
    reason: str
    evidence: tuple[tuple[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class EvidenceLedger:
    revision: str
    source_sha256: str
    root_sha256: str
    backend_fingerprint: str
    entries: tuple[LedgerEntry, ...]

    @property
    def fingerprint(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class DecodedTopology:
    typed_span_ids: tuple[str, ...]
    edge_ids: tuple[str, ...]
    role_ids: tuple[str, ...]
    identity_ids: tuple[str, ...]
    score: float
    visited_states: int
    complete: bool
    unresolved: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ValidationCertificate:
    revision: str
    root_sha256: str
    candidate_fingerprint: str
    decoded_fingerprint: str
    topology_fingerprint: str
    persistence_fingerprint: str
    checks: tuple[str, ...]
    valid: bool

    @property
    def fingerprint(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class CompilationArtifact:
    revision: str
    disposition: str
    transaction_id: str
    source_sha256: str
    root_sha256: str
    compiler_fingerprint: str
    backend_fingerprint: str
    nodes: tuple[Any, ...]
    relations: tuple[Any, ...]
    request_nodes: tuple[Any, ...]
    request_relations: tuple[Any, ...]
    persistent_nodes: tuple[Any, ...]
    persistent_relations: tuple[Any, ...]
    opaque_spans: tuple[tuple[int, int], ...]
    unresolved: tuple[str, ...]
    failure_codes: tuple[str, ...]
    candidate_fingerprint: str = ""
    topology_fingerprint: str = ""
    persistence_fingerprint: str = ""
    ledger: EvidenceLedger | None = None
    certificate: ValidationCertificate | None = None

    def __post_init__(self) -> None:
        allowed = {"accepted", "accepted_closed_subset", "provisional", "clarification_required",
                   "resource_exhausted", "invalid_root", "backend_failure", "quarantined"}
        if self.disposition not in allowed:
            raise ValueError("COMPILATION_DISPOSITION_INVALID")
        if self.activation_eligible and (self.certificate is None or not self.certificate.valid):
            raise ValueError("ACTIVATION_REQUIRES_CERTIFICATE")

    @property
    def activation_eligible(self) -> bool:
        return self.disposition in {"accepted", "accepted_closed_subset"}

    @property
    def structurally_valid(self) -> bool:
        return self.certificate is not None and self.certificate.valid

    @property
    def field_lane(self) -> str:
        if self.activation_eligible:
            return "active"
        return "provisional" if self.disposition == "provisional" else "none"

    @property
    def trace(self) -> tuple[LedgerEntry, ...]:
        return self.ledger.entries if self.ledger else ()


CompilationResult = CompilationArtifact


class AttentionBackend(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def encode(self, source: SourceEnvelope, root: RootIndex) -> TokenEncoding: ...
    def score_spans(self, source: SourceEnvelope, encoding: TokenEncoding, root: RootIndex) -> tuple[tuple[SpanHypothesis, ...], tuple[TypedSpanHypothesis, ...]]: ...
    def score_relations(self, spans: tuple[SpanHypothesis, ...], typed: tuple[TypedSpanHypothesis, ...], root: RootIndex) -> tuple[EdgeHypothesis, ...]: ...
    def score_roles(self, edges: tuple[EdgeHypothesis, ...], spans: tuple[SpanHypothesis, ...], typed: tuple[TypedSpanHypothesis, ...], root: RootIndex) -> tuple[RoleHypothesis, ...]: ...
    def score_identity(self, spans: tuple[SpanHypothesis, ...], typed: tuple[TypedSpanHypothesis, ...], root: RootIndex) -> tuple[IdentityHypothesis, ...]: ...


class TopologyDecoder(Protocol):
    def decode(self, candidates: CandidateIR, root: RootIndex) -> DecodedTopology: ...
