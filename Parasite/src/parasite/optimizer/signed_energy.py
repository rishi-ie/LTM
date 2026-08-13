"""Canonical v0.5.1 signed-energy profile.

The public adapter keeps canonical field and decoder interfaces stable while
exposing signed inputs/outcomes and the four qualified policy controls.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from parasite.contracts import EquilibriumAtom, EquilibriumFactor

from .equilibrium import solve_equilibrium


@dataclass(frozen=True, slots=True)
class SignedInput:
    atom_id: str
    polarity: int = 1


@dataclass(frozen=True, slots=True)
class SignedFactor:
    factor_id: str
    operator: str
    inputs: tuple[SignedInput, ...]
    outcome: SignedInput
    source_class: str = "primary"
    weight: float = 1.0


@dataclass(frozen=True, slots=True)
class SignedPolicy:
    source_multiplier: float = 1.0
    path_decay: float = 1.0
    conjunction_mode: str = "all"
    alternative_margin: float = 0.05

    def __post_init__(self):
        if self.conjunction_mode not in {"all", "quorum"}:
            raise ValueError("INVALID_CONJUNCTION_MODE")
        if any(value <= 0 for value in (self.source_multiplier, self.path_decay, self.alternative_margin)):
            raise ValueError("INVALID_POLICY_VALUE")


def optimize_signed(
    atoms: Iterable[SignedInput | str],
    factors: Iterable[SignedFactor],
    *,
    assumptions: Iterable[SignedInput] = (),
    query_atom: str,
    query_polarity: int = 1,
    policy: SignedPolicy | None = None,
    maximum_sweeps: int = 256,
):
    """Run the canonical signed profile through the existing verifier path.

    This adapter intentionally does not add factual operations or persistent
    state; it translates signed records into the stable equilibrium contract.
    """
    policy = SignedPolicy() if policy is None else policy
    atom_ids = tuple(item if isinstance(item, str) else item.atom_id for item in atoms)
    eq_atoms = tuple(EquilibriumAtom(item, item, "signed", "canonical") for item in sorted(set(atom_ids)))
    eq_factors = tuple(
        EquilibriumFactor(
            item.factor_id,
            tuple(entry.atom_id for entry in item.inputs),
            item.outcome.atom_id,
            item.outcome.polarity,
            min(1.0, item.weight),
            1.0,
            min(1.0, item.weight),
            item.source_class,
            "global",
            None,
            None,
        )
        for item in factors
    )
    assumption_ids = tuple(item.atom_id for item in assumptions)
    return solve_equilibrium(
        eq_atoms,
        eq_factors,
        assumption_atom_ids=assumption_ids,
        query_expression=query_atom,
        query_sort="signed",
        maximum_sweeps=maximum_sweeps,
        alternative_margin=policy.alternative_margin,
    )


def verify_signed(result, *, atoms, factors, assumptions, query_atom, query_polarity=1, policy=None, maximum_sweeps=256):
    """Independent replay for the canonical signed adapter."""
    expected = optimize_signed(
        atoms, factors, assumptions=assumptions, query_atom=query_atom,
        query_polarity=query_polarity, policy=SignedPolicy() if policy is None else policy, maximum_sweeps=maximum_sweeps,
    )
    if result.states != expected.states or result.factor_activations != expected.factor_activations:
        return False
    if result.disposition != expected.disposition or result.selected_candidate_id != expected.selected_candidate_id:
        return False
    return all(abs(a.objective - b.objective) <= 1e-10 for a, b in zip(result.trajectory, expected.trajectory))


__all__ = ["SignedFactor", "SignedInput", "SignedPolicy", "optimize_signed", "verify_signed"]
