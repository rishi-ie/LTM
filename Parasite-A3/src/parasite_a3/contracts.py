from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any


def stable_hash(value: Any) -> str:
    import json
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()).hexdigest()


def _id(value: str, name: str) -> None:
    if not value or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value):
        raise ValueError(f"invalid {name}")


@dataclass(frozen=True, slots=True)
class SemanticSourceMumbrane:
    mumbrane_id: str
    exact_text: str
    source_start: int
    source_end: int
    source_id: str
    source_hash: str
    semantic_vector: tuple[float, ...]
    minimal_kind: str
    polarity: int
    modality: str
    attribution: str
    tenant: str
    reality: str
    scope: str
    valid_from: int | None = None
    valid_to: int | None = None
    provenance_hash: str = ""
    generation: str = ""

    def __post_init__(self) -> None:
        _id(self.mumbrane_id, "mumbrane_id"); _id(self.source_id, "source_id")
        _id(self.tenant, "tenant"); _id(self.reality, "reality"); _id(self.scope, "scope")
        if self.source_start < 0 or self.source_end < self.source_start or self.polarity not in {-1, 0, 1}:
            raise ValueError("invalid source range or polarity")
        if self.valid_from is not None and self.valid_to is not None and self.valid_from > self.valid_to:
            raise ValueError("invalid validity interval")
        if not self.semantic_vector or not all(math.isfinite(float(x)) for x in self.semantic_vector):
            raise ValueError("invalid semantic vector")


@dataclass(frozen=True, slots=True)
class SemanticQuery:
    query_id: str
    text: str
    tenant: str
    reality: str
    scope: str = "global"
    valid_at: int | None = None
    lane: str = "semantic"
    adapter_id: str | None = None

    def __post_init__(self) -> None:
        _id(self.query_id, "query_id"); _id(self.tenant, "tenant"); _id(self.reality, "reality"); _id(self.scope, "scope")
        if self.lane not in {"semantic", "adapter", "structured"}:
            raise ValueError("unsupported lane")
        if self.lane == "adapter" and not self.adapter_id:
            raise ValueError("adapter lane requires adapter_id")


@dataclass(frozen=True, slots=True)
class RetrievedSource:
    mumbrane_id: str
    exact_text: str
    similarity: float
    generation: str
    provenance_hash: str
    source_hash: str


@dataclass(frozen=True, slots=True)
class EphemeralFactorBundle:
    query_id: str
    adapter_id: str
    adapter_revision: str
    source_hashes: tuple[str, ...]
    factors: tuple[Any, ...]
    bundle_hash: str
    ephemeral: bool = True


@dataclass(frozen=True, slots=True)
class A3Result:
    lane: str
    retrieved_sources: tuple[RetrievedSource, ...] = ()
    verified_conclusion: str | None = None
    opposing_evidence: tuple[str, ...] = ()
    verification_status: str = "unknown"
    abstention_reason: str | None = None
    certificate: tuple[str, ...] = ()
    factor_bundle_hash: str | None = None
