from __future__ import annotations

from .compiler import compile_question
from .optimizer import solve_spec


def solve_question(question, bodies, policy, *, has_knowledge: bool = True):
    del bodies
    return solve_spec(compile_question(question), policy, has_knowledge=has_knowledge)
