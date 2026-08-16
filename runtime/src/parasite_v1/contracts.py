"""Stable public contracts for the Parasite v1 candidate."""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass, is_dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np

IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
DISPOSITIONS = frozenset({"answer", "tension", "abstain", "clarification_required", "decline"})


def plain(value: Any) -> Any:
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    if isinstance(value, bytes):
        return {"bytes_sha256": hashlib.sha256(value).hexdigest(), "length": len(value)}
    if isinstance(value, np.ndarray):
        return value.tolist()
    return value


def canonical(value: Any) -> str:
    return json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    payload = value if isinstance(value, bytes) else canonical(value).encode()
    return hashlib.sha256(payload).hexdigest()


def _identity(value: str, name: str) -> None:
    if not isinstance(value, str) or IDENTITY.fullmatch(value) is None:
        raise ValueError(f"{name.upper()}_INVALID")


def _sha(value: str, name: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError(f"{name.upper()}_INVALID")


def _unit(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name.upper()}_INVALID")
    if not math.isfinite(float(value)) or not 0 <= float(value) <= 1:
        raise ValueError(f"{name.upper()}_INVALID")


@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    tenant_id: str
    reality_id: str
    source_id: str
    tier: Literal["primary", "weight", "secondary"]
    source_bytes: bytes
    source_sha256: str
    media_type: str = "text/plain; charset=utf-8"
    origin: str = "local"
    authority: float = 1.0
    scope_id: str = "global"
    valid_from: int | None = None
    valid_to: int | None = None
    session_id: str | None = None
    kind: Literal["factual", "behavioral_policy", "reasoning_policy"] = "factual"
    document_anchor_text: str | None = None

    def __post_init__(self) -> None:
        for value, name in (
            (self.tenant_id, "tenant_id"),
            (self.reality_id, "reality_id"),
            (self.source_id, "source_id"),
            (self.scope_id, "scope_id"),
        ):
            _identity(value, name)
        if self.tier not in {"primary", "weight", "secondary"}:
            raise ValueError("TIER_INVALID")
        if self.kind not in {"factual", "behavioral_policy", "reasoning_policy"}:
            raise ValueError("SOURCE_KIND_INVALID")
        if self.kind in {"behavioral_policy", "reasoning_policy"} and self.tier != "primary":
            raise ValueError("POLICY_SOURCE_PRIMARY_REQUIRED")
        if digest(self.source_bytes) != self.source_sha256:
            raise ValueError("SOURCE_HASH_MISMATCH")
        try:
            self.source_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("SOURCE_UTF8_INVALID") from exc
        if self.document_anchor_text is not None and (
            not self.document_anchor_text.strip()
            or self.document_anchor_text not in self.text
        ):
            raise ValueError("DOCUMENT_ANCHOR_INVALID")
        _unit(self.authority, "source_authority")
        if self.tier == "secondary" and not self.session_id:
            raise ValueError("SECONDARY_SESSION_REQUIRED")
        if self.tier != "secondary" and self.session_id is not None:
            raise ValueError("PERSISTENT_SESSION_FORBIDDEN")
        if self.session_id is not None:
            _identity(self.session_id, "session_id")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from > self.valid_to
        ):
            raise ValueError("VALIDITY_INTERVAL_INVALID")

    @classmethod
    def from_text(cls, *, text: str, **values: Any) -> SourceEnvelope:
        encoded = text.encode("utf-8")
        return cls(source_bytes=encoded, source_sha256=digest(encoded), **values)

    @property
    def text(self) -> str:
        return self.source_bytes.decode("utf-8")


def normalized_anchor_text(text: str) -> str:
    """Frozen v10 anchor identity normalization; never used for vector edges."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@dataclass(frozen=True, slots=True)
class SourceSpan:
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    text: str

    def validate(self, source: SourceEnvelope) -> None:
        if not 0 <= self.char_start < self.char_end <= len(source.text):
            raise ValueError("GROUNDING_CHAR_RANGE_INVALID")
        if source.text[self.char_start : self.char_end] != self.text:
            raise ValueError("GROUNDING_CHAR_MISMATCH")
        encoded = source.source_bytes[self.byte_start : self.byte_end]
        if not 0 <= self.byte_start < self.byte_end <= len(source.source_bytes):
            raise ValueError("GROUNDING_BYTE_RANGE_INVALID")
        if encoded.decode("utf-8") != self.text:
            raise ValueError("GROUNDING_BYTE_MISMATCH")


@dataclass(frozen=True, slots=True)
class DocumentAnchor:
    text: str
    span: SourceSpan
    identity_key: str
    source_sha256: str
    tenant_id: str
    reality_id: str
    scope_id: str
    valid_from: int | None
    valid_to: int | None


@dataclass(frozen=True, slots=True)
class CompilerFingerprint:
    endpoint: str
    requested_model: str
    reported_model: str
    role: Literal["document_compiler", "prompt_compiler", "decoder"]
    prompt_revision: str
    schema_revision: str
    temperature: float
    top_p: float
    maximum_tokens: int
    timeout_seconds: int
    retry_limit: int
    encoder_sha256: str
    projection_revision: str

    def __post_init__(self) -> None:
        if self.requested_model not in {"MiniMax-M3", "MiniMax-M2.7"} or self.reported_model != self.requested_model:
            raise ValueError("COMPILER_MODEL_MISMATCH")
        if self.role not in {"document_compiler", "prompt_compiler", "decoder"}:
            raise ValueError("COMPILER_ROLE_INVALID")
        _unit(self.temperature, "temperature")
        _unit(self.top_p, "top_p")
        _sha(self.encoder_sha256, "encoder_sha256")

    @property
    def sha256(self) -> str:
        return digest(self)


@dataclass(frozen=True, slots=True)
class TemporaryMumbraneProposal:
    segment: SourceSpan
    inbound: tuple[SourceSpan, ...]
    outbound: tuple[SourceSpan, ...]
    context: tuple[SourceSpan, ...]
    polarity: Literal["positive", "negative"]
    modality: str
    confidence: float
    opaque: bool = False
    relation_families: tuple[str, ...] = ()
    quotation: bool = False
    ambiguity: str = "none"
    identity_candidates: tuple[str, ...] = ()
    opaque_spans: tuple[SourceSpan, ...] = ()
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _unit(self.confidence, "compiler_confidence")
        if self.polarity not in {"positive", "negative"}:
            raise ValueError("POLARITY_INVALID")


@dataclass(frozen=True, slots=True)
class DirectionalSlot:
    vector_row: int
    direction: Literal["inbound", "outbound", "context"]
    grounding: SourceSpan
    confidence: float

    def __post_init__(self) -> None:
        if self.vector_row < 0 or self.direction not in {"inbound", "outbound", "context"}:
            raise ValueError("DIRECTIONAL_SLOT_INVALID")
        _unit(self.confidence, "slot_confidence")


@dataclass(frozen=True, slots=True)
class VectorMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    tier: str
    session_id: str | None
    segment: SourceSpan
    content_row: int
    inbound: tuple[DirectionalSlot, ...]
    outbound: tuple[DirectionalSlot, ...]
    context: tuple[DirectionalSlot, ...]
    authority: float
    confidence: float
    directional_evidence_eligible: bool
    compiler_evidence_sha256: str
    sidecar_sha256: str
    mumbrane_sha256: str
    inbound_identity_texts: tuple[str, ...] = ()
    outbound_identity_texts: tuple[str, ...] = ()
    inbound_identity_keys: tuple[str, ...] = ()
    outbound_identity_keys: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identity(self.source_id, "source_id")
        for value, name in (
            (self.source_sha256, "source_sha256"),
            (self.compiler_evidence_sha256, "compiler_evidence_sha256"),
            (self.sidecar_sha256, "sidecar_sha256"),
            (self.mumbrane_sha256, "mumbrane_sha256"),
        ):
            _sha(value, name)
        _unit(self.authority, "authority")
        _unit(self.confidence, "confidence")
        if self.content_row < 0:
            raise ValueError("CONTENT_ROW_INVALID")


@dataclass(frozen=True, slots=True)
class RootProgram:
    revision: str
    tenant_id: str
    reality_id: str
    model: str
    endpoint: str
    encoder_path: str
    encoder_manifest_sha256: str
    dimensions: int
    slot_limit: int
    field_limit: int
    maximum_depth: int
    tier_priors: tuple[tuple[str, float], ...]
    semantic_confidence_threshold: float
    persistence_confidence_threshold: float
    energy: tuple[tuple[str, float], ...]
    optimizer: tuple[tuple[str, float | int], ...]
    limits: tuple[tuple[str, int], ...]
    compiler_policy: tuple[tuple[str, tuple[str, ...]], ...] = ()
    frontier_policy: tuple[tuple[str, str | int], ...] = ()
    behavior_policy: tuple[tuple[str, tuple[str, ...]], ...] = ()
    minimap_policy: tuple[tuple[str, str | int], ...] = ()
    reasoning_policy: tuple[tuple[str, str | int | float], ...] = ()

    REQUIRED = frozenset({
        "revision", "tenant_id", "reality_id", "model", "endpoint", "encoder_path",
        "encoder_manifest_sha256", "dimensions", "slot_limit", "field_limit",
        "maximum_depth", "tier_priors", "semantic_confidence_threshold",
        "persistence_confidence_threshold", "energy", "optimizer", "limits",
    })

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> RootProgram:
        revision = value.get("revision")
        required = cls.REQUIRED if revision == "parasite-root/vector-native-1" else (
            cls.REQUIRED | {"compiler_policy"}
        )
        if revision in {"parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16"}:
            required |= {"frontier_policy"}
        if revision in {"parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16"}:
            required |= {"behavior_policy"}
        if revision in {"parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16"}:
            required |= {"minimap_policy"}
        if revision in {"parasite-root/vector-native-17", "parasite-root/vector-native-18"}:
            required |= {"frontier_policy", "behavior_policy", "minimap_policy", "reasoning_policy"}
        if set(value) != required:
            raise ValueError("ROOT_SCHEMA_INVALID")
        root = cls(
            **{key: value[key] for key in (
                "revision", "tenant_id", "reality_id", "model", "endpoint",
                "encoder_path", "encoder_manifest_sha256", "dimensions", "slot_limit",
                "field_limit", "maximum_depth", "semantic_confidence_threshold",
                "persistence_confidence_threshold",
            )},
            tier_priors=tuple(sorted((key, float(item)) for key, item in value["tier_priors"].items())),
            energy=tuple(sorted((key, float(item)) for key, item in value["energy"].items())),
            optimizer=tuple(sorted(value["optimizer"].items())),
            limits=tuple(sorted((key, int(item)) for key, item in value["limits"].items())),
            compiler_policy=tuple(sorted((key, tuple(item)) for key, item in value.get("compiler_policy", {}).items())),
            frontier_policy=tuple(sorted(value.get("frontier_policy", {}).items())),
            behavior_policy=tuple(sorted((key, tuple(item)) for key, item in value.get("behavior_policy", {}).items())),
            minimap_policy=tuple(sorted(value.get("minimap_policy", {}).items())),
            reasoning_policy=tuple(sorted(value.get("reasoning_policy", {}).items())),
        )
        root.validate()
        return root

    @classmethod
    def load(cls, path: str | Path) -> RootProgram:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def validate(self) -> None:
        if self.revision == "parasite-root/vector-native-18":
            # Root v18 intentionally preserves the complete v17 resource and
            # policy envelope; only request/field/decoder semantics change.
            replace(self, revision="parasite-root/vector-native-17").validate()
            return
        _identity(self.tenant_id, "tenant_id")
        _identity(self.reality_id, "reality_id")
        if (
            self.revision not in {"parasite-root/vector-native-1", "parasite-root/vector-native-2", "parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"}
            or (self.model != "MiniMax-M3" if self.revision not in {"parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} else self.model != "MiniMax-M2.7")
            or self.endpoint not in {
                "https://api.minimax.io/v1/text/chatcompletion_v2",
                "https://api.minimax.io/v1/chat/completions",
                "https://api.minimax.io/anthropic/v1/messages",
            }
            or (self.revision.endswith(("-10", "-11", "-12")) and self.endpoint != "https://api.minimax.io/v1/chat/completions")
            or (self.revision in {"parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} and self.endpoint != "https://api.minimax.io/anthropic/v1/messages")
            or self.encoder_path != ".models/all-MiniLM-L6-v2"
            or self.encoder_manifest_sha256
            != "94b7c8fa7f9690a69944a642d5b50dcd2985a3784421c1af212a18d424916043"
        ):
            raise ValueError("ROOT_MODEL_INVALID")
        expected_field_limit = 10_000 if self.revision.endswith(("-6", "-7", "-8", "-9", "-10", "-11", "-12", "-13", "-14", "-15", "-16", "-17")) else (32 if self.revision.endswith(("-4", "-5")) else 256)
        if (self.dimensions, self.slot_limit, self.field_limit, self.maximum_depth) != (
            384, 8, expected_field_limit, 4,
        ):
            raise ValueError("ROOT_BOUNDARY_INVALID")
        priors = dict(self.tier_priors)
        if priors != {"primary": 1.0, "secondary": 0.9, "weight": 1.0}:
            raise ValueError("ROOT_TIER_PRIORS_INVALID")
        expected_semantic_threshold = 0.8 if self.revision in {"parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} else 0.9
        if self.semantic_confidence_threshold != expected_semantic_threshold:
            raise ValueError("ROOT_SEMANTIC_THRESHOLD_INVALID")
        if self.persistence_confidence_threshold != 0.95:
            raise ValueError("ROOT_PERSISTENCE_THRESHOLD_INVALID")
        default_energy = {
            "acceptance_margin": 0.05, "compatibility_floor": 0.5,
            "compatibility_weight": 1.0, "incompatibility_penalty": 4.0,
            "length_cost": 0.15, "prompt_weight": 4.0, "relevance_floor": 0.5,
        }
        energy = dict(self.energy)
        v16_calibration_values = {
            "prompt_weight": {2.0, 4.0, 6.0},
            "compatibility_weight": {0.5, 1.0, 2.0},
            "length_cost": {0.05, 0.15, 0.3},
            "compatibility_floor": {0.4, 0.5, 0.6},
            "relevance_floor": {0.4, 0.5, 0.6},
            "acceptance_margin": {0.05, 0.1, 0.2},
        }
        calibrated_v16 = (
            self.revision.endswith("-16")
            and set(energy) == set(default_energy)
            and energy.get("incompatibility_penalty") == 4.0
            and all(energy.get(key) in values for key, values in v16_calibration_values.items())
        )
        if energy != default_energy and not calibrated_v16:
            raise ValueError("ROOT_ENERGY_INVALID")
        if dict(self.optimizer) != {
            "accepted_energy_tolerance": 1e-10, "backtracking_retries": 8,
            "convergence_tolerance": 1e-7, "learning_rate": 0.5,
            "maximum_steps": 48, "restarts": 4,
        }:
            raise ValueError("ROOT_OPTIMIZER_INVALID")
        expected_tokens = 1536 if self.revision in {"parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} else (1024 if self.revision == "parasite-root/vector-native-9" else (2048 if self.revision == "parasite-root/vector-native-8" else 4096))
        if dict(self.limits) != {
            "maximum_model_tokens": expected_tokens, "maximum_prompt_bytes": 65536,
            "maximum_response_sentences": 16, "maximum_segments": 512,
            "maximum_source_bytes": 1048576, "repair_attempts": 1,
            "timeout_seconds": 90 if self.revision in {"parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} else 60,
        }:
            raise ValueError("ROOT_LIMITS_INVALID")
        if self.revision == "parasite-root/vector-native-2" and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"),
            "batch_size": ("8",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v2", "identity-384"),
            "relation_families": ("causal", "conditional", "constraint", "dependency", "identity", "temporal"),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision in {"parasite-root/vector-native-3", "parasite-root/vector-native-4", "parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7"} and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"),
            "batch_size": ("8",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v3", "exact-identity-plus-vector"),
            "relation_families": ("causal", "conditional", "constraint", "dependency", "identity", "temporal"),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision == "parasite-root/vector-native-8" and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"),
            "batch_bytes": ("6144",), "batch_size": ("4",),
            "endpoint_chars": ("384",), "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"), "projection": ("directional-projection-v3", "exact-identity-plus-vector"),
            "relation_families": ("causal", "conditional", "constraint", "dependency", "identity", "temporal"),
            "relation_limit": ("1",),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision == "parasite-root/vector-native-9" and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"), "batch_bytes": ("6144",),
            "batch_size": ("4",), "endpoint_chars": ("384",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v3", "exact-identity-plus-vector"),
            "relation_families": ("causal", "conditional", "constraint", "dependency", "identity", "temporal"),
            "relation_limit": ("1",),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision in {"parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14"} and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"), "batch_bytes": ("4096",),
            "batch_size": ("2",), "endpoint_chars": ("384",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v3", "normalized-anchor-exact-v1"),
            "relation_families": ("causal", "conditional", "constraint", "dependency", "identity", "temporal"),
            "relation_limit": ("2",),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision == "parasite-root/vector-native-15" and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"), "batch_bytes": ("4096",),
            "batch_size": ("2",), "endpoint_chars": ("384",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v3", "grounded-alias-clusters-v1"),
            "relation_families": ("attribute", "authorship", "causal", "conditional", "constraint", "dependency", "identity", "kinship", "location", "membership", "temporal"),
            "relation_limit": ("2",),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        if self.revision in {"parasite-root/vector-native-16", "parasite-root/vector-native-17"} and dict(self.compiler_policy) != {
            "ambiguity": ("none", "semantic", "multiple_groundings"), "batch_bytes": ("4096",),
            "batch_size": ("2",), "endpoint_chars": ("384",),
            "modalities": ("asserted", "conditional", "may", "necessary", "prohibited", "quoted"),
            "polarities": ("positive", "negative"),
            "projection": ("directional-projection-v3", "uniform-energy-v1"),
            "relation_families": ("semantic",), "relation_limit": ("2",),
        }:
            raise ValueError("ROOT_COMPILER_POLICY_INVALID")
        expected_frontier = ({
            "beam_width": 8, "branching": "projected_flow", "checkpoint_revision": "none",
            "maximum_iterations": 1, "maximum_path_length": 4,
            "maximum_start_anchors": 4, "maximum_terminal_candidates": 8,
        } if self.revision.endswith(("-15", "-16", "-17")) else {
            "beam_width": 1, "branching": "projected_flow", "checkpoint_revision": "none",
            "maximum_iterations": 1, "maximum_path_length": 4,
            "maximum_start_anchors": 1, "maximum_terminal_candidates": 1,
        } if self.revision.endswith(("-13", "-14")) else {
            "beam_width": 8, "branching": "verified_beam", "checkpoint_revision": "frontier-checkpoint-v3",
            "maximum_iterations": 8, "maximum_path_length": 32,
            "maximum_start_anchors": 4, "maximum_terminal_candidates": 8,
        } if self.revision.endswith(("-10", "-11", "-12")) else {
            "branching": "unique", "checkpoint_revision": "frontier-checkpoint-v2",
            "maximum_iterations": 8, "maximum_path_length": 32,
        } if self.revision.endswith(("-6", "-7", "-8", "-9")) else {
            "branching": "unique", "checkpoint_revision": "frontier-checkpoint-v1",
            "maximum_iterations": 2, "maximum_path_length": 8,
        })
        if self.revision.endswith(("-4", "-5", "-6", "-7", "-8", "-9", "-10", "-11", "-12", "-13", "-14", "-15", "-16", "-17")) and dict(self.frontier_policy) != expected_frontier:
            raise ValueError("ROOT_FRONTIER_POLICY_INVALID")
        if not self.revision.endswith(("-4", "-5", "-6", "-7", "-8", "-9", "-10", "-11", "-12", "-13", "-14", "-15", "-16", "-17")) and self.frontier_policy:
            raise ValueError("ROOT_FRONTIER_POLICY_INVALID")
        expected_behavior = {
            "actions": ("answer", "clarification_required", "abstain", "decline"),
            "conditions": ("prompt", "verified_answer", "unverified", "tension"),
            "intents": ("grounded_question", "ambiguous_request", "missing_information_request", "restricted_request"),
            "phases": ("pre_verification", "post_verification"),
            "presentation": ("inherit", "brief", "detailed"),
        }
        if self.revision in {"parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} and dict(self.behavior_policy) != expected_behavior:
            raise ValueError("ROOT_BEHAVIOR_POLICY_INVALID")
        if self.revision not in {"parasite-root/vector-native-5", "parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} and self.behavior_policy:
            raise ValueError("ROOT_BEHAVIOR_POLICY_INVALID")
        expected_minimap = {
            "active_window_limit": 32, "posting_shards": 16,
            "revision": "minimap-v1", "work_counter_revision": "work-counters-v1",
        }
        if self.revision in {"parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} and dict(self.minimap_policy) != expected_minimap:
            raise ValueError("ROOT_MINIMAP_POLICY_INVALID")
        if self.revision not in {"parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-8", "parasite-root/vector-native-9", "parasite-root/vector-native-10", "parasite-root/vector-native-11", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17"} and self.minimap_policy:
            raise ValueError("ROOT_MINIMAP_POLICY_INVALID")
        expected_reasoning = {
            "factor_maximum": 2.0, "factor_minimum": 1.0,
            "instruction_limit": 4, "policy_weight": 0.25,
            "revision": "reasoning-policy-v1",
        }
        if self.revision == "parasite-root/vector-native-17" and dict(self.reasoning_policy) != expected_reasoning:
            raise ValueError("ROOT_REASONING_POLICY_INVALID")
        if self.revision != "parasite-root/vector-native-17" and self.reasoning_policy:
            raise ValueError("ROOT_REASONING_POLICY_INVALID")

    @property
    def sha256(self) -> str:
        return digest(self)

    def as_config(self) -> dict[str, Any]:
        return {
            "revision": self.revision, "tenant_id": self.tenant_id,
            "reality_id": self.reality_id, "model": self.model,
            "endpoint": self.endpoint, "encoder_path": self.encoder_path,
            "encoder_manifest_sha256": self.encoder_manifest_sha256,
            "dimensions": self.dimensions, "slot_limit": self.slot_limit,
            "field_limit": self.field_limit, "maximum_depth": self.maximum_depth,
            "tier_priors": dict(self.tier_priors),
            "semantic_confidence_threshold": self.semantic_confidence_threshold,
            "persistence_confidence_threshold": self.persistence_confidence_threshold,
            "energy": dict(self.energy), "optimizer": dict(self.optimizer),
            "limits": dict(self.limits),
            **({"compiler_policy": {key: list(value) for key, value in self.compiler_policy}}
               if self.compiler_policy else {}),
            **({"frontier_policy": dict(self.frontier_policy)} if self.frontier_policy else {}),
            **({"behavior_policy": {key: list(value) for key, value in self.behavior_policy}}
               if self.behavior_policy else {}),
            **({"minimap_policy": dict(self.minimap_policy)} if self.minimap_policy else {}),
            **({"reasoning_policy": dict(self.reasoning_policy)} if self.reasoning_policy else {}),
        }

    def prior(self, tier: str) -> float:
        return dict(self.tier_priors)[tier]

    def energy_value(self, name: str) -> float:
        return dict(self.energy)[name]

    def optimizer_value(self, name: str) -> float | int:
        return dict(self.optimizer)[name]

    def limit(self, name: str) -> int:
        return dict(self.limits)[name]

    def policy(self, name: str) -> tuple[str, ...]:
        return dict(self.compiler_policy)[name]

    def frontier_value(self, name: str) -> str | int:
        return dict(self.frontier_policy)[name]

    def behavior(self, name: str) -> tuple[str, ...]:
        return dict(self.behavior_policy)[name]

    def minimap_value(self, name: str) -> str | int:
        return dict(self.minimap_policy)[name]

    def reasoning_value(self, name: str) -> str | int | float:
        return dict(self.reasoning_policy)[name]


@dataclass(frozen=True, slots=True)
class PromptBoundary:
    request_id: str
    prompt_sha256: str
    prompt_text: str
    start_spans: tuple[SourceSpan, ...]
    goal_spans: tuple[SourceSpan, ...]
    constraints: tuple[str, ...]
    scope_id: str
    requested_time: int | None
    policy_ids: tuple[str, ...]
    presentation: str
    compiler_sha256: str
    intent: str = "grounded_question"
    answer_type: str = "text"
    goal_mode: Literal["explicit", "open"] = "explicit"
    semantic_spans: tuple[SourceSpan, ...] = ()


@dataclass(frozen=True, slots=True)
class PolicyMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    span: SourceSpan
    intent: str
    phase: Literal["pre_verification", "post_verification"]
    condition: Literal["prompt", "verified_answer", "unverified", "tension"]
    action: Literal["answer", "clarification_required", "abstain", "decline"]
    citations_required: bool
    uncertainty_required: bool
    presentation: Literal["inherit", "brief", "detailed"]
    compiler_sha256: str
    mumbrane_sha256: str


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    intent: str
    phase: str
    condition: str
    action: str
    citations_required: bool
    uncertainty_required: bool
    presentation: str
    policy_mumbrane_ids: tuple[str, ...]
    source_spans: tuple[SourceSpan, ...]
    decision_sha256: str


@dataclass(frozen=True, slots=True)
class ReasoningPolicyMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    span: SourceSpan
    opcode: Literal["tier_preference", "authority_preference", "shorter_paths"]
    selector: str | None
    factor: float
    scope_id: str
    reality_id: str
    compiler_sha256: str
    mumbrane_sha256: str

    def __post_init__(self) -> None:
        if self.opcode not in {"tier_preference", "authority_preference", "shorter_paths"}:
            raise ValueError("REASONING_POLICY_OPCODE_INVALID")
        if self.opcode == "tier_preference":
            if self.selector not in {"primary", "weight", "secondary"}:
                raise ValueError("REASONING_POLICY_SELECTOR_INVALID")
        elif self.selector is not None:
            raise ValueError("REASONING_POLICY_SELECTOR_INVALID")
        if not math.isfinite(float(self.factor)) or not 1.0 <= float(self.factor) <= 2.0:
            raise ValueError("REASONING_POLICY_FACTOR_INVALID")
        for value, name in (
            (self.source_sha256, "source_sha256"),
            (self.compiler_sha256, "compiler_sha256"),
            (self.mumbrane_sha256, "mumbrane_sha256"),
        ):
            _sha(value, name)


@dataclass(frozen=True, slots=True)
class PromptMumbrane:
    mumbrane_id: str
    request_id: str
    kind: Literal["start", "goal", "query", "annotation"]
    span: SourceSpan
    vector: tuple[float, ...]
    authority: float
    compiler_sha256: str
    identity_text: str | None = None
    identity_key: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in {"start", "goal", "query", "annotation"} or self.authority != 0.0:
            raise ValueError("PROMPT_MUMBRANE_INVALID")
        if len(self.vector) != 384:
            raise ValueError("PROMPT_MUMBRANE_VECTOR_INVALID")
        if (self.identity_text is None) != (self.identity_key is None):
            raise ValueError("PROMPT_MUMBRANE_IDENTITY_INVALID")


@dataclass(frozen=True, slots=True)
class RequestField:
    generation_sha256: str
    evidence_mumbrane_ids: tuple[str, ...]
    prompt_mumbranes: tuple[PromptMumbrane, ...]
    identity_fingerprint: str = ""
    secondary_assertion_count: int = 0
    secondary_preference_count: int = 0
    policy_decision_sha256: str = ""
    reasoning_policy_ids: tuple[str, ...] = ()
    reasoning_policy_sha256: str = ""


@dataclass(frozen=True, slots=True, order=True)
class IdentityPosting:
    identity_key: str
    mumbrane_id: str
    slot: int


@dataclass(frozen=True, slots=True)
class IdentityIndex:
    inbound: tuple[IdentityPosting, ...]
    outbound: tuple[IdentityPosting, ...]
    index_sha256: str


@dataclass(frozen=True, slots=True)
class IdentityPostingManifest:
    generation_sha256: str
    inbound_blocks: tuple[tuple[str, str], ...]
    outbound_blocks: tuple[tuple[str, str], ...]
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class InferenceWorkCounters:
    posting_visits: int = 0
    metadata_loads: int = 0
    vector_loads: int = 0
    transition_evaluations: int = 0
    optimizer_evaluations: int = 0
    oracle_evaluations: int = 0


@dataclass(frozen=True, slots=True)
class ExclusionCertificate:
    generation_sha256: str
    visited_blocks: tuple[str, ...]
    excluded_count: int
    boundary_keys: tuple[str, ...]
    unresolved_exclusions: tuple[str, ...]
    certificate_sha256: str


@dataclass(frozen=True, slots=True)
class RequestMinimap:
    generation_sha256: str
    start_key: str
    goal_key: str
    active_mumbrane_ids: tuple[str, ...]
    transitions: tuple[tuple[str, str], ...]
    inclusion_reasons: tuple[tuple[str, str], ...]
    exclusion_certificate: ExclusionCertificate
    work: InferenceWorkCounters
    minimap_sha256: str


@dataclass(frozen=True, slots=True)
class FrontierState:
    iteration: int
    generation_sha256: str
    assembled_mumbrane_ids: tuple[str, ...]
    frontier_identity_keys: tuple[str, ...]
    visited_mumbrane_ids: tuple[str, ...]
    checkpoint_sha256: str


@dataclass(frozen=True, slots=True)
class FrontierWindowResult:
    iteration: int
    problem_sha256: str
    optimizer_sha256: str
    oracle_sha256: str
    selected_mumbrane_ids: tuple[str, ...]
    energy: float
    margin: float


@dataclass(frozen=True, slots=True)
class FrontierOptimizationResult:
    disposition: str
    selected_mumbrane_ids: tuple[str, ...]
    windows: tuple[FrontierWindowResult, ...]
    energy: float
    failure_codes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SessionEvidenceProposal:
    span: SourceSpan
    kind: Literal["assertion", "preference"]
    confidence: float

    def __post_init__(self) -> None:
        if self.kind not in {"assertion", "preference"}:
            raise ValueError("SESSION_EVIDENCE_KIND_INVALID")
        _unit(self.confidence, "session_evidence_confidence")


@dataclass(frozen=True, slots=True)
class FieldGeneration:
    generation_sha256: str
    parent_sha256: str | None
    root_sha256: str
    compiler_sha256: str
    mumbrane_sha256s: tuple[str, ...]
    active_source_ids: tuple[str, ...]
    tombstoned_source_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FlowProblem:
    problem_id: str
    mumbrane_ids: tuple[str, ...]
    start_relevance: np.ndarray
    goal_relevance: np.ndarray
    compatibility: np.ndarray
    maximum_depth: int
    prompt_weight: float
    compatibility_weight: float
    length_cost: float
    cue_relevance: np.ndarray | None = None
    context_relevance: np.ndarray | None = None
    policy_bias: np.ndarray | None = None
    policy_weight: float = 0.0
    reasoning_policy_ids: tuple[str, ...] = ()
    reasoning_policy_sha256: str = ""
    null_energy: float | None = None

    def __post_init__(self) -> None:
        start = np.asarray(self.start_relevance, dtype=np.float64)
        goal = np.asarray(self.goal_relevance, dtype=np.float64)
        matrix = np.asarray(self.compatibility, dtype=np.float64)
        if start.shape != goal.shape or start.shape != (len(self.mumbrane_ids),):
            raise ValueError("FLOW_RELEVANCE_SHAPE_INVALID")
        if matrix.shape != (len(self.mumbrane_ids), len(self.mumbrane_ids)):
            raise ValueError("FLOW_COMPATIBILITY_SHAPE_INVALID")
        cues = self.cue_relevance
        if cues is not None:
            cues = np.asarray(cues, dtype=np.float64)
            if cues.ndim != 2 or cues.shape[1:] != (len(self.mumbrane_ids),) or cues.shape[0] > 4:
                raise ValueError("FLOW_CUE_SHAPE_INVALID")
            if not np.isfinite(cues).all():
                raise ValueError("FLOW_CUE_INVALID")
            cues.setflags(write=False)
        context = self.context_relevance
        if context is not None:
            context = np.asarray(context, dtype=np.float64)
            if context.shape != (len(self.mumbrane_ids),) or not np.isfinite(context).all():
                raise ValueError("FLOW_CONTEXT_SHAPE_INVALID")
            context.setflags(write=False)
        policy = self.policy_bias
        if policy is not None:
            policy = np.asarray(policy, dtype=np.float64)
            if policy.shape != (len(self.mumbrane_ids),) or not np.isfinite(policy).all():
                raise ValueError("FLOW_POLICY_SHAPE_INVALID")
            policy.setflags(write=False)
        if not math.isfinite(float(self.policy_weight)) or not 0.0 <= float(self.policy_weight) <= 1.0:
            raise ValueError("FLOW_POLICY_WEIGHT_INVALID")
        if bool(self.reasoning_policy_ids) != bool(self.reasoning_policy_sha256):
            raise ValueError("FLOW_POLICY_IDENTITY_INVALID")
        if self.null_energy is not None and not math.isfinite(float(self.null_energy)):
            raise ValueError("FLOW_NULL_ENERGY_INVALID")
        if self.reasoning_policy_sha256:
            _sha(self.reasoning_policy_sha256, "reasoning_policy_sha256")
        if not 1 <= self.maximum_depth <= 4 or not all(
            np.isfinite(item).all() for item in (start, goal, matrix)
        ):
            raise ValueError("FLOW_PROBLEM_INVALID")
        for item in (start, goal, matrix):
            item.setflags(write=False)
        object.__setattr__(self, "start_relevance", start)
        object.__setattr__(self, "goal_relevance", goal)
        object.__setattr__(self, "compatibility", matrix)
        object.__setattr__(self, "cue_relevance", cues)
        object.__setattr__(self, "context_relevance", context)
        object.__setattr__(self, "policy_bias", policy)


@dataclass(frozen=True, slots=True)
class OptimizationStep:
    depth: int
    restart: int
    step: int
    energy: float
    residual: float
    accepted: bool
    learning_rate: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(float(item)) for item in (
            self.energy, self.residual, self.learning_rate,
        )):
            raise ValueError("OPTIMIZER_TRACE_NONFINITE")


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    disposition: str
    selected_path: tuple[int, ...]
    phase_activations: tuple[tuple[float, ...], ...]
    transition_flows: tuple[tuple[tuple[float, ...], ...], ...]
    energy: float
    margin: float
    trace: tuple[OptimizationStep, ...]
    failure_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not math.isfinite(float(self.energy)) or not math.isfinite(float(self.margin)):
            raise ValueError("OPTIMIZER_RESULT_NONFINITE")


@dataclass(frozen=True, slots=True)
class OracleCertificate:
    optimum_path: tuple[int, ...]
    runner_up_path: tuple[int, ...]
    optimum_energy: float
    runner_up_energy: float
    margin: float
    verified: bool
    failure_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not all(math.isfinite(float(item)) for item in (
            self.optimum_energy, self.runner_up_energy, self.margin,
        )):
            raise ValueError("ORACLE_NONFINITE")


@dataclass(frozen=True, slots=True)
class CanonicalClaim:
    claim_id: str
    realization_id: str
    text: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CanonicalGroundedResult:
    disposition: str
    claims: tuple[CanonicalClaim, ...]
    tensions: tuple[str, ...]
    abstention_reason: str | None
    selected_mumbranes: tuple[str, ...]
    supporting_spans: tuple[SourceSpan, ...]
    energy: float
    margin: float
    root_sha256: str
    generation_sha256: str
    request_sha256: str
    optimizer_trace_sha256: str
    oracle_sha256: str
    result_sha256: str
    reasoning_policy_ids: tuple[str, ...] = ()
    reasoning_policy_sha256: str = ""
    policy_energy: float = 0.0

    def __post_init__(self) -> None:
        if self.disposition not in DISPOSITIONS:
            raise ValueError("RESULT_DISPOSITION_INVALID")
        if not all(math.isfinite(float(item)) for item in (self.energy, self.margin, self.policy_energy)):
            raise ValueError("RESULT_NONFINITE")


@dataclass(frozen=True, slots=True)
class RenderedResponse:
    disposition: str
    response_text: str
    renderer: str
    claim_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MutationReceipt:
    disposition: str
    transaction_id: str
    parent_generation_sha256: str | None
    generation_sha256: str | None
    artifact_sha256s: tuple[str, ...]
    failure_codes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RuntimeAnswer:
    canonical: CanonicalGroundedResult
    response: RenderedResponse
    generation_sha256: str
    trace: tuple[tuple[str, Any], ...]


@dataclass(frozen=True, slots=True)
class QueryRequest:
    tenant_id: str
    reality_id: str
    session_id: str
    request_id: str
    prompt: str

    def __post_init__(self) -> None:
        for value, name in (
            (self.tenant_id, "tenant_id"), (self.reality_id, "reality_id"),
            (self.session_id, "session_id"), (self.request_id, "request_id"),
        ):
            _identity(value, name)
        if not self.prompt.strip():
            raise ValueError("PROMPT_EMPTY")
