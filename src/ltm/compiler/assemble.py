"""Deprecated module retained only to make the architectural boundary explicit.

Topology is now produced by ``BoundedExactDecoder`` followed by ``materialize`` and
``RootValidator``. There is intentionally no greedy assembly entry point.
"""

from .decoder import BoundedExactDecoder
from .materialize import RootValidator, materialize

__all__ = ["BoundedExactDecoder", "RootValidator", "materialize"]
