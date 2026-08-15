"""Parasite v1 candidate public API."""

from .environment import load_local_environment

load_local_environment()

from .contracts import (
    ExclusionCertificate,
    FrontierOptimizationResult,
    FrontierState,
    FrontierWindowResult,
    IdentityIndex,
    IdentityPosting,
    IdentityPostingManifest,
    InferenceWorkCounters,
    PolicyDecision,
    PolicyMumbrane,
    QueryRequest,
    RequestMinimap,
    SourceEnvelope,
)
from .runtime import ParasiteRuntime

__version__ = "1.0.0a13"
__all__ = [
    "ExclusionCertificate",
    "FrontierOptimizationResult",
    "FrontierState",
    "FrontierWindowResult",
    "IdentityIndex",
    "IdentityPosting",
    "IdentityPostingManifest",
    "InferenceWorkCounters",
    "ParasiteRuntime",
    "PolicyDecision",
    "PolicyMumbrane",
    "QueryRequest",
    "RequestMinimap",
    "SourceEnvelope",
    "__version__",
]
