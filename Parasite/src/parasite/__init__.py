"""Parasite 0.2 root-driven local runtime with explicit legacy compatibility."""

from .contracts import IngestRequest, QueryRequest

__all__ = ["IngestRequest", "ParasiteRuntime", "QueryRequest"]
__version__ = "0.2.0"


def __getattr__(name: str):
    """Load the dependency-bearing v0.1 runtime only for explicit legacy use."""
    if name == "ParasiteRuntime":
        from .runtime import ParasiteRuntime
        return ParasiteRuntime
    raise AttributeError(name)
