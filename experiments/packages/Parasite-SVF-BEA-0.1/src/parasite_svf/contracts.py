"""Immutable contracts and canonical hashing for SVF-BEA 0.1."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

SCHEMA = "svf-bea/0.1"


def plain(value: Any) -> Any:
    if dataclasses.is_dataclass(value):
        return {field.name: plain(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, bytes):
        return {"sha256": hashlib.sha256(value).hexdigest(), "length": len(value)}
    if isinstance(value, tuple):
        return [plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    return value


def canonical(value: Any) -> str:
    return json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def bytes_digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


@dataclass(frozen=True, slots=True)
class SemanticVectorRoot:
    revision: str = "parasite-root/svf-bea-0.1"
    tenant_id: str = "local"
    reality_id: str = "standard"
    encoder_model: str = "all-MiniLM-L6-v2"
    encoder_manifest_sha256: str = ""
    tokenizer_sha256: str = ""
    execution_profile_sha256: str = ""
    ontology_registry_sha256: str = ""
    bea_root_sha256: str = ""
    encoder_dimension: int = 384
    window_source_wordpieces: int = 254
    window_overlap_wordpieces: int = 64
    window_stride_wordpieces: int = 192
    maximum_documents: int = 8
    maximum_sentences: int = 64
    maximum_relation_atoms: int = 512
    maximum_factors: int = 1024
    maximum_topology_depth: int = 8
    maximum_bea_sweeps: int = 64

    def validate(self) -> None:
        if self.revision != "parasite-root/svf-bea-0.1":
            raise ValueError("SVF_ROOT_REVISION_INVALID")
        if (self.encoder_dimension, self.window_source_wordpieces) != (384, 254):
            raise ValueError("SVF_ROOT_ENCODER_BOUNDARY_INVALID")
        if (self.window_overlap_wordpieces, self.window_stride_wordpieces) != (64, 192):
            raise ValueError("SVF_ROOT_WINDOW_BOUNDARY_INVALID")
        if (
            self.maximum_documents,
            self.maximum_sentences,
            self.maximum_relation_atoms,
            self.maximum_factors,
            self.maximum_topology_depth,
            self.maximum_bea_sweeps,
        ) != (8, 64, 512, 1024, 8, 64):
            raise ValueError("SVF_ROOT_RESOURCE_BOUNDARY_INVALID")

    @property
    def sha256(self) -> str:
        return digest((SCHEMA, self))


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    source_id: str
    source_bytes: bytes
    source_group: str
    authority: float = 1.0
    reality_id: str = "standard"
    scope_id: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    media_type: str = "text/markdown"

    def __post_init__(self) -> None:
        if not self.source_id or not self.source_group:
            raise ValueError("SVF_SOURCE_ID_INVALID")
        if not math.isfinite(self.authority) or not 0.0 <= self.authority <= 1.0:
            raise ValueError("SVF_SOURCE_AUTHORITY_INVALID")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from > self.valid_to
        ):
            raise ValueError("SVF_SOURCE_TIME_INVALID")

    @property
    def source_sha256(self) -> str:
        return bytes_digest(self.source_bytes)

    @property
    def envelope_sha256(self) -> str:
        return digest((SCHEMA, self))


@dataclass(frozen=True, slots=True)
class SourceRecord:
    source_id: str
    source_sha256: str
    envelope_sha256: str
    source_group: str
    authority: float
    reality_id: str
    scope_id: str
    valid_from: int | None
    valid_to: int | None
    media_type: str


@dataclass(frozen=True, slots=True)
class WindowRecord:
    window_id: str
    source_id: str
    token_start: int
    token_end: int
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int


@dataclass(frozen=True, slots=True)
class TokenAnchor:
    token_anchor_id: str
    source_id: str
    token_id: int
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    document_token_index: int
    owner_window_id: str
    owner_window_position: int
    overlap: bool
    vector_row: int


@dataclass(frozen=True, slots=True)
class SentenceAnchor:
    sentence_id: str
    source_id: str
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    text: str
    token_anchor_ids: tuple[str, ...]
    vector_row: int
    source_group: str
    authority: float
    reality_id: str
    scope_id: str
    valid_from: int | None
    valid_to: int | None
    normalized_text_sha256: str


@dataclass(frozen=True, slots=True)
class SemanticVectorField:
    generation_sha256: str
    root_sha256: str
    parent_sha256: str | None
    sources: tuple[SourceRecord, ...]
    windows: tuple[WindowRecord, ...]
    tokens: tuple[TokenAnchor, ...]
    sentences: tuple[SentenceAnchor, ...]
    token_vectors_sha256: str
    sentence_vectors_sha256: str
    token_vector_rows: int
    sentence_vector_rows: int
    compilation_report_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("generation_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class PrototypeExample:
    relation: str
    subject: str
    object: str
    question: str


@dataclass(frozen=True, slots=True)
class OntologyProfile:
    profile_id: str
    profile_sha256: str
    relations: tuple[str, ...]
    prototype_sha256: str
    exemplar_sha256: str
    temperature: float = 0.1
    threshold: float = 0.5

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("profile_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class KernelCase:
    case_id: str
    profile_id: str
    expected_relation: str
    subject: str
    object: str
    question: str


@dataclass(frozen=True, slots=True)
class SentenceGeometry:
    sentence_id: str
    token_start: int
    token_count: int
    relation_start: int
    relation_count: int


@dataclass(frozen=True, slots=True)
class SBQFieldArtifacts:
    field: SemanticVectorField
    geometry: tuple[SentenceGeometry, ...]
    token_vectors: bytes
    sentence_vectors: bytes
    token_relations: bytes
    attention_cache: bytes

    @property
    def sha256(self) -> str:
        return digest((
            "sbq-field-artifacts/1", self.field.generation_sha256, self.geometry,
            bytes_digest(self.token_vectors), bytes_digest(self.sentence_vectors),
            bytes_digest(self.token_relations), bytes_digest(self.attention_cache),
        ))


@dataclass(frozen=True, slots=True)
class SemanticRequest:
    request_sha256: str
    request_id: str
    field_sha256: str
    profile_sha256: str
    subject_sentence_id: str
    object_sentence_id: str
    question: str
    reality_id: str = "standard"
    scope_id: str = "global"
    valid_at: int | None = None

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("request_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class ProjectionHeadManifest:
    manifest_sha256: str
    relations: tuple[str, ...]
    feature_dimension: int
    hidden_dimension: int
    seed: int
    training_sha256: str
    calibration_sha256: str
    weights_sha256: str
    temperature: float
    threshold: float

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("manifest_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class ProjectedRelation:
    subject_sentence_id: str
    object_sentence_id: str
    relation: str
    probabilities: tuple[tuple[str, float], ...]
    positive_mass: float
    opposing_mass: float
    unknown_mass: float
    accepted: bool
    exact_override: str | None
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class PairExclusion:
    subject_sentence_id: str
    object_sentence_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class EphemeralFieldProgram:
    program_sha256: str
    field_sha256: str
    request_sha256: str
    profile_sha256: str
    evaluated_pair_count: int
    projected: tuple[ProjectedRelation, ...]
    exclusions: tuple[PairExclusion, ...]
    bea_field_sha256: str
    bea_request_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("program_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class ProjectionCertificate:
    certificate_sha256: str
    program_sha256: str
    pair_count: int
    projected_sha256: str
    lowered_sha256: str
    verified: bool
    failure_codes: tuple[str, ...] = ()

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("certificate_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class SBQControl:
    control_id: str
    kind: str
    sources: tuple[tuple[str, str, str], ...]
    subject_text: str
    object_text: str
    question: str
    expected_relation: str
    expected_disposition: str


@dataclass(frozen=True, slots=True)
class SBQCase:
    case_id: str
    category: str
    sources: tuple[tuple[str, str, str], ...]
    subject_text: str
    object_text: str
    question: str
    expected_relation: str
    expected_disposition: str
    controls: tuple[SBQControl, ...] = ()


@dataclass(frozen=True, slots=True)
class SBQResult:
    case_id: str
    expected_relation: str
    selected_relation: str | None
    disposition: str
    projection_verified: bool
    equilibrium_verified: bool
    response_text: str
    replay_equal: bool
    program_sha256: str
    authorization_sha256: str
