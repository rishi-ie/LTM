"""Parasite v1 candidate public API."""

from .contracts import (
    FrontierOptimizationResult,
    FrontierState,
    FrontierWindowResult,
    IdentityIndex,
    IdentityPosting,
    PolicyDecision,
    PolicyMumbrane,
    QueryRequest,
    SourceEnvelope,
)
from .runtime import ParasiteRuntime

__version__ = "1.0.0a5"
__all__ = [
    "FrontierOptimizationResult",
    "FrontierState",
    "FrontierWindowResult",
    "IdentityIndex",
    "IdentityPosting",
    "ParasiteRuntime",
    "PolicyDecision",
    "PolicyMumbrane",
    "QueryRequest",
    "SourceEnvelope",
    "__version__",
]
