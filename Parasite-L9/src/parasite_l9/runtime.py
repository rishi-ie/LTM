from __future__ import annotations

from .contracts import Atom, L9Factor, Prompt
from .optimizer import solve
from .policy import compile_policy


class L9Runtime:
    """Small isolated runtime; no Parasite or L8 optimizer dependency."""

    def ask(self, atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...], prompt: Prompt, policy_text: str, **options: bool):
        policy = compile_policy(policy_text)
        return policy, solve(atoms, factors, prompt, policy, **options)
