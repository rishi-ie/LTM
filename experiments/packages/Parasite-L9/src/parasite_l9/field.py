from __future__ import annotations

import hashlib
import random

from .contracts import Atom, L9Factor, SignedLiteral, digest


def _id(seed: int, label: str) -> str:
    return hashlib.sha256(f"{seed}:{label}".encode()).hexdigest()[:24]


def build_reality(reality_key: str, seed: int, factors_per_reality: int = 64) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...], dict[str, str]]:
    rng = random.Random(seed)
    atoms: list[Atom] = [Atom(_id(seed, "seed"), _id(seed, "seed-expression"))]
    factors: list[L9Factor] = []
    source_classes = {"source-pos": "audited", "source-neg": "community"}
    previous = {1: SignedLiteral(atoms[0].atom_id, 1), -1: SignedLiteral(atoms[0].atom_id, 1)}
    marked_targets = {1: {1, 5, 10, 20}, -1: {1, 5, 10, 20}}
    for polarity in (1, -1):
        for hop in range(1, 21):
            atom_id = _id(seed, f"target:{hop}") if hop in marked_targets[polarity] else _id(seed, f"hidden:{polarity}:{hop}")
            expression = _id(seed, f"query:{hop}") if hop in marked_targets[polarity] else _id(seed, f"hidden:{polarity}:{hop}")
            if not any(atom.atom_id == atom_id for atom in atoms):
                atoms.append(Atom(atom_id, expression))
            outcome = SignedLiteral(atom_id, polarity)
            factors.append(L9Factor(_id(seed, f"factor:{polarity}:{hop}"), (previous[polarity],), outcome, f"source-{'pos' if polarity > 0 else 'neg'}", source_classes[f"source-{'pos' if polarity > 0 else 'neg'}"], 1.0, 1.0, 1.0, "global", reality_key))
            previous[polarity] = outcome
    # A separate two-input body and opaque legal distractors complete the fixed field size.
    left = Atom(_id(seed, "left"), _id(seed, "left-expression")); right = Atom(_id(seed, "right"), _id(seed, "right-expression")); conjunction = Atom(_id(seed, "conjunction"), _id(seed, "conjunction-expression"))
    atoms.extend((left, right, conjunction))
    factors.append(L9Factor(_id(seed, "conjunction-factor"), (SignedLiteral(left.atom_id, 1), SignedLiteral(right.atom_id, 1)), SignedLiteral(conjunction.atom_id, 1), "source-conjunction", "audited", 1.0, 1.0, 1.0, "global", reality_key))
    source_classes["source-conjunction"] = "audited"
    while len(factors) < factors_per_reality:
        index = len(factors)
        input_atom = Atom(_id(seed, f"distractor-input:{index}"), _id(seed, f"distractor-input-expression:{index}"))
        output_atom = Atom(_id(seed, f"distractor-output:{index}"), _id(seed, f"distractor-output-expression:{index}"))
        atoms.extend((input_atom, output_atom))
        source_key = f"distractor-{index}"
        source_classes[source_key] = "distractor"
        factors.append(L9Factor(_id(seed, f"distractor-factor:{index}"), (SignedLiteral(input_atom.atom_id, 1),), SignedLiteral(output_atom.atom_id, 1), source_key, "distractor", rng.uniform(0.2, 0.8), 1.0, 1.0, "global", reality_key))
    return tuple(atoms), tuple(factors), source_classes


def field_manifest(reality_key: str, atoms: tuple[Atom, ...], factors: tuple[L9Factor, ...]) -> dict[str, object]:
    return {"reality_key": reality_key, "atom_count": len(atoms), "factor_count": len(factors), "field_hash": digest({"atoms": [atom.__dict__ if hasattr(atom, "__dict__") else (atom.atom_id, atom.expression, atom.sort) for atom in atoms], "factors": [(factor.body_id, [(item.atom_id, item.polarity) for item in factor.input_literals], (factor.outcome_literal.atom_id, factor.outcome_literal.polarity)) for factor in factors]})}
