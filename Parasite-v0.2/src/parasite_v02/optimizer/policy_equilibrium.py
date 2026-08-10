"""Frozen L9 policy-equilibrium bridge over v0.2 structured field factors."""

from __future__ import annotations

from typing import Any

from parasite_v02.contracts import EquilibriumAtom, EquilibriumFactor
from parasite_v02.integrity import digest


def solve_policy_equilibrium(
    atoms: tuple[EquilibriumAtom, ...], factors: tuple[EquilibriumFactor, ...], *, query_id: str,
    reality_id: str, scope_key: str, valid_at: int | None, assumptions: tuple[tuple[str, int], ...],
    query_expression: str, query_sort: str, policy: Any, maximum_sweeps: int,
) -> tuple[Any, dict[str, object], str]:
    """Use the frozen exact L9 engine and its independent evaluator as the bounded authority."""
    try:
        from parasite_l9.contracts import Atom, L9Factor, Prompt, SignedLiteral
        from parasite_l9.evaluator import verify_result
        from parasite_l9.optimizer import solve
    except ImportError as exc:
        raise ValueError("POLICY_ENGINE_UNAVAILABLE") from exc
    l9_atoms = tuple(Atom(item.atom_id, item.expression, item.sort) for item in atoms)
    l9_factors = tuple(L9Factor(
        item.body_id, tuple(SignedLiteral(atom_id, polarity) for atom_id, polarity in item.signed_inputs),
        SignedLiteral(item.outcome_atom_id, item.outcome_polarity), item.independent_source_key,
        item.source_class, item.authority, item.confidence, item.base_weight, item.scope_key,
        reality_id, item.valid_from, item.valid_to,
    ) for item in factors)
    prompt = Prompt(query_id, reality_id, scope_key, valid_at,
                    tuple(SignedLiteral(atom_id, polarity) for atom_id, polarity in assumptions),
                    query_expression, query_sort)
    result = solve(l9_atoms, l9_factors, prompt, policy, maximum_sweeps=maximum_sweeps)
    verification = verify_result(result, l9_atoms, l9_factors, prompt, policy)
    state_hash = digest({
        "atoms": result.atom_states, "factors": result.factor_activations, "trajectory": result.trajectory,
        "disposition": result.disposition, "selected": result.selected_literal, "policy": result.policy_hash,
    })
    return result, verification, state_hash
