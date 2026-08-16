"""Frozen contracts for the bounded Parasite v19 BEA lane."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..contracts import SourceSpan, digest, plain

ROOT_REVISION = "parasite-root/bea-19"


@dataclass(frozen=True, slots=True)
class BEARoot:
    revision: str
    tenant_id: str
    reality_id: str
    tier_priors: tuple[tuple[str, float], ...]
    maximum_atoms: int = 2048
    maximum_factors: int = 4096
    maximum_premises: int = 8
    maximum_depth: int = 20
    maximum_sweeps: int = 256
    residual_tolerance: float = 1e-8
    objective_tolerance: float = 1e-10
    activation_threshold: float = 0.5
    tension_threshold: float = 0.5
    alternative_margin: float = 0.05
    language_compiler: tuple[tuple[str, Any], ...] = ()

    @classmethod
    def load(cls, path: str | Path) -> BEARoot:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        required = {
            "revision",
            "tenant_id",
            "reality_id",
            "tier_priors",
            "maximum_atoms",
            "maximum_factors",
            "maximum_premises",
            "maximum_depth",
            "maximum_sweeps",
            "residual_tolerance",
            "objective_tolerance",
            "activation_threshold",
            "tension_threshold",
            "alternative_margin",
        }
        if not isinstance(value, dict) or set(value) not in {frozenset(required), frozenset((*required, "language_compiler"))}:
            raise ValueError("BEA_ROOT_SCHEMA_INVALID")
        priors = value["tier_priors"]
        if isinstance(priors, dict):
            priors = tuple(priors.items())
        if not isinstance(priors, (list, tuple)):
            raise TypeError("BEA_ROOT_PRIORS_INVALID")
        language_compiler = value.get("language_compiler", {})
        if isinstance(language_compiler, dict):
            language_compiler = tuple(language_compiler.items())
        if not isinstance(language_compiler, (list, tuple)):
            raise TypeError("BEA_LANGUAGE_COMPILER_PROFILE_INVALID")
        root = cls(
            revision=str(value["revision"]),
            tenant_id=str(value["tenant_id"]),
            reality_id=str(value["reality_id"]),
            tier_priors=tuple(sorted((str(k), float(v)) for k, v in priors)),
            language_compiler=tuple(sorted((str(key), item) for key, item in language_compiler)),
            **{
                key: value[key]
                for key in required - {"revision", "tenant_id", "reality_id", "tier_priors"}
            },
        )
        root.validate()
        return root

    def validate(self) -> None:
        if self.revision != ROOT_REVISION:
            raise ValueError("BEA_ROOT_REVISION_INVALID")
        if dict(self.tier_priors) != {"primary": 1.0, "secondary": 0.9, "weight": 1.0}:
            raise ValueError("BEA_ROOT_PRIORS_INVALID")
        if (
            self.maximum_atoms,
            self.maximum_factors,
            self.maximum_premises,
            self.maximum_depth,
            self.maximum_sweeps,
        ) != (2048, 4096, 8, 20, 256):
            raise ValueError("BEA_ROOT_BOUNDARY_INVALID")
        expected = (1e-8, 1e-10, 0.5, 0.5, 0.05)
        actual = (
            self.residual_tolerance,
            self.objective_tolerance,
            self.activation_threshold,
            self.tension_threshold,
            self.alternative_margin,
        )
        if actual != expected or not all(math.isfinite(item) for item in actual):
            raise ValueError("BEA_ROOT_NUMERIC_INVALID")
        if self.language_compiler and dict(self.language_compiler) != {
            "endpoint": "https://api.minimax.io/anthropic/v1/messages",
            "model": "MiniMax-M2.7",
            "profile": "minimax-anthropic-v1",
            "prompt_revision": "bea-semantic-sentence/1",
            "schema_revision": "bea-semantic-records/1",
        }:
            raise ValueError("BEA_LANGUAGE_COMPILER_PROFILE_INVALID")

    @property
    def sha256(self) -> str:
        return digest(self)

    def prior(self, tier: str) -> float:
        try:
            return dict(self.tier_priors)[tier]
        except KeyError as exc:
            raise ValueError("TIER_INVALID") from exc


@dataclass(frozen=True, slots=True)
class SignedLiteral:
    atom_id: str
    polarity: int

    def __post_init__(self) -> None:
        if not self.atom_id or self.polarity not in (-1, 1):
            raise ValueError("SIGNED_LITERAL_INVALID")


@dataclass(frozen=True, slots=True)
class FieldAtom:
    atom_id: str
    predicate: str
    arguments: tuple[str, ...]
    sort: str
    canonical_text: str


@dataclass(frozen=True, slots=True)
class Provenance:
    provenance_id: str
    source_id: str
    source_sha256: str
    record_type: str
    record_id: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class FieldFactor:
    factor_id: str
    operator: str
    inputs: tuple[SignedLiteral, ...]
    outcome: SignedLiteral
    source_id: str
    source_sha256: str
    independent_source_key: str
    authority: float
    confidence: float
    base_weight: float
    reality_id: str
    scope_id: str
    valid_from: int | None
    valid_to: int | None
    provenance_id: str

    @property
    def weight(self) -> float:
        return min(1.0, self.authority * self.confidence * self.base_weight)


@dataclass(frozen=True, slots=True)
class OpaqueEvidence:
    source_id: str
    source_sha256: str
    span: SourceSpan
    reason: str


@dataclass(frozen=True, slots=True)
class FieldGeneration:
    generation_sha256: str
    parent_sha256: str | None
    root_sha256: str
    compiler_sha256: str
    atoms: tuple[FieldAtom, ...]
    factors: tuple[FieldFactor, ...]
    contexts: tuple[tuple[str, Any], ...]
    provenance: tuple[Provenance, ...]
    source_groups: tuple[tuple[str, tuple[str, ...]], ...]
    active_source_ids: tuple[str, ...]
    tombstoned_source_ids: tuple[str, ...]
    opaque_evidence: tuple[OpaqueEvidence, ...] = ()
    optional_geometry: tuple[()] = ()

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("generation_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class TargetPattern:
    predicate: str
    arguments: tuple[str, ...]
    sort: str = "Prop"

    def __post_init__(self) -> None:
        if not self.predicate or sum(item == "?answer" for item in self.arguments) > 1:
            raise ValueError("REQUEST_TARGET_INVALID")


@dataclass(frozen=True, slots=True)
class RequestProgram:
    request_sha256: str
    request_id: str
    tenant_id: str
    reality_id: str
    session_id: str
    pinned_generation_sha256: str
    target: TargetPattern
    clamps: tuple[SignedLiteral, ...]
    scope_id: str
    valid_at: int | None
    policy: tuple[tuple[str, Any], ...]
    maximum_sweeps: int

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("request_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class AtomState:
    atom_id: str
    positive: float
    negative: float
    tension: float


@dataclass(frozen=True, slots=True)
class EquilibriumStep:
    sweep: int
    objective: float
    residual: float
    accepted: bool
    state_sha256: str


@dataclass(frozen=True, slots=True)
class Candidate:
    atom_id: str
    polarity: int
    value: str
    activation: float
    opposition: float
    margin: float
    supporting_factor_ids: tuple[str, ...]
    opposing_factor_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LatentState:
    atom_states: tuple[AtomState, ...]
    factor_activations: tuple[tuple[str, float], ...]


@dataclass(frozen=True, slots=True)
class FactorContribution:
    factor_id: str
    target: float
    activation: float
    objective: float


@dataclass(frozen=True, slots=True)
class EquilibriumCertificate:
    certificate_sha256: str
    field_sha256: str
    request_sha256: str
    root_sha256: str
    state: LatentState
    contributions: tuple[FactorContribution, ...]
    objective: float
    residual: float
    trajectory: tuple[EquilibriumStep, ...]
    candidates: tuple[Candidate, ...]
    selected: Candidate | None
    disposition: str
    null_selected: bool
    applicable_factor_ids: tuple[str, ...]
    excluded_factor_ids: tuple[str, ...]
    decisive_factor_ids: tuple[str, ...] = ()
    verified: bool = False
    failure_codes: tuple[str, ...] = ()

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("certificate_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class AuthorizedClaim:
    claim_id: str
    text: str
    atom_id: str
    polarity: int
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AuthorizedResultBundle:
    authorization_sha256: str
    disposition: str
    claims: tuple[AuthorizedClaim, ...]
    alternatives: tuple[AuthorizedClaim, ...]
    uncertainty: str | None
    supporting_evidence: tuple[Provenance, ...]
    opposing_evidence: tuple[Provenance, ...]
    permitted_disclosures: tuple[str, ...]
    certificate_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("authorization_sha256", None)
        return value


@dataclass(frozen=True, slots=True)
class RenderedResult:
    disposition: str
    response_text: str
    renderer: str
    claim_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RuntimeAnswer:
    canonical: AuthorizedResultBundle
    response: RenderedResult
    generation_sha256: str
    certificate: EquilibriumCertificate
    trace: tuple[tuple[str, Any], ...]
