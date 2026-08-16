"""Parasite v1 candidate public API."""

from .environment import load_local_environment

load_local_environment()

from .bea import (
    AuthorizedResultBundle,
    BEARoot,
    DocumentCompilerBridge,
    EquilibriumCertificate,
    LanguageCompilationReport,
    LatentState,
    MiniMaxBEACompilerBridge,
    RequestCompilerBridge,
    RequestProgram,
)
from .bea import (
    FieldGeneration as BEAFieldGeneration,
)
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
    ReasoningPolicyMumbrane,
    RequestMinimap,
    SourceEnvelope,
)
from .runtime import ParasiteRuntime

__version__ = "1.0.0a19"
__all__ = [
    "AuthorizedResultBundle",
    "BEAFieldGeneration",
    "BEARoot",
    "DocumentCompilerBridge",
    "EquilibriumCertificate",
    "ExclusionCertificate",
    "FrontierOptimizationResult",
    "FrontierState",
    "FrontierWindowResult",
    "IdentityIndex",
    "IdentityPosting",
    "IdentityPostingManifest",
    "InferenceWorkCounters",
    "LanguageCompilationReport",
    "LatentState",
    "MiniMaxBEACompilerBridge",
    "ParasiteRuntime",
    "PolicyDecision",
    "PolicyMumbrane",
    "QueryRequest",
    "ReasoningPolicyMumbrane",
    "RequestCompilerBridge",
    "RequestMinimap",
    "RequestProgram",
    "SourceEnvelope",
    "__version__",
]
