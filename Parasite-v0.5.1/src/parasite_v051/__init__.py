"""Recovered v0.5.1 signed-energy optimizer.

This package is intentionally standalone: it is the recovery reference used
to qualify the optimizer before it is wired into the canonical runtime.
"""
from .contracts import Atom, Clamp, Factor, Field, Query, Result
from .energy import optimize
from .policy import compile_policy, policy_hash

__all__ = ["Atom", "Clamp", "Factor", "Field", "Query", "Result", "compile_policy", "optimize", "policy_hash"]
