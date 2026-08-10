from __future__ import annotations

from .contracts import (
    Factor,
    FolioEquilibriumResult,
    FolioQuery,
    FolioReality,
    Literal,
    ProofStep,
    hash_json,
)
from .fol import Formula, parse, supported_reason


def _literal_from_formula(formula: Formula, variable: str | None = None, binding: str | None = None) -> Literal:
    polarity = True
    if formula.op == "not":
        polarity = False
        formula = formula.args[0]
    if formula.op != "atom" or formula.value is None:
        raise ValueError("NON_LITERAL")
    name, raw = formula.value.split("(", 1)
    arguments = tuple(raw[:-1].split(",")) if raw[:-1] else ()
    if variable and binding:
        arguments = tuple(binding if item == variable else item for item in arguments)
    return Literal(name, arguments, polarity)


def _conjuncts(formula: Formula) -> list[Formula]:
    if formula.op == "and":
        return _conjuncts(formula.args[0]) + _conjuncts(formula.args[1])
    return [formula]


def compile_folio_world(reality_id: str, premises_fol: list[str], source_hash: str) -> FolioReality:
    """Compile only the declared safe Horn fragment; never approximate others."""
    parsed = [parse(source) for source in premises_fol]
    for formula in parsed:
        reason = supported_reason(formula)
        if reason:
            raise ValueError(f"UNSUPPORTED_LOGIC:{reason}")
    constants: set[str] = set()
    for formula in parsed:
        text = formula.canonical()
        constants.update(item for item in text.replace("(", ",").replace(")", ",").split(",") if item and item[0].islower() and item not in {"x", "y", "z"})
    premises: list[Literal] = []
    factors: list[Factor] = []
    for index, formula in enumerate(parsed):
        variable = None
        if formula.op == "forall":
            variable, formula = formula.value, formula.args[0]
        if formula.op == "implies":
            body = _conjuncts(formula.args[0])
            outcome = formula.args[1]
            bindings = sorted(constants) if variable else [None]
            for binding in bindings:
                inputs = tuple(_literal_from_formula(item, variable, binding) for item in body)
                target = _literal_from_formula(outcome, variable, binding)
                factors.append(Factor(f"rule-{index}-{binding or 'ground'}", inputs, target, source_key="folio"))
        else:
            for item in _conjuncts(formula):
                premises.append(_literal_from_formula(item))
    return compile_reality(reality_id, tuple(sorted(set(premises))), tuple(factors), source_hash)


def compile_folio_query(query_id: str, reality: FolioReality, conclusion_fol: str) -> FolioQuery:
    formula = parse(conclusion_fol)
    reason = supported_reason(formula)
    if reason:
        raise ValueError(f"UNSUPPORTED_LOGIC:{reason}")
    if formula.op == "forall":
        # A universal conclusion is not accepted as a point query by this finite
        # saturation runtime; the eligibility audit should have rejected it.
        raise ValueError("UNSUPPORTED_LOGIC:universal_query")
    return FolioQuery(query_id, reality.reality_id, _literal_from_formula(formula), reality.source_hash)


def compile_reality(reality_id: str, premises: tuple[Literal, ...], factors: tuple[Factor, ...], source_hash: str) -> FolioReality:
    if len(premises) + len(factors) > 512:
        raise ValueError("MUMBRANE_LIMIT")
    payload = {"reality_id": reality_id, "premises": [x.key() for x in premises], "factors": [f.body_id for f in factors], "source_hash": source_hash}
    generation = hash_json(payload)
    return FolioReality(reality_id, premises, factors, source_hash, len(premises) + len(factors), generation)


def solve(reality: FolioReality, query: FolioQuery, *, policy: str = "correct", max_sweeps: int = 64) -> FolioEquilibriumResult:
    if query.reality_id != reality.reality_id or query.source_hash != reality.source_hash:
        return _result(query, reality, "unknown", 0.0, 0.0, (), 0, 1.0)
    known = set(reality.premise_literals)
    frontier = set(known)
    proof: list[ProofStep] = []
    objective = 1.0
    if policy != "correct":
        max_sweeps = min(max_sweeps, 1)
    for sweep in range(1, max_sweeps + 1):
        additions: set[Literal] = set()
        for factor in reality.factors:
            if factor.outcome in known or not all(item in known for item in factor.inputs):
                continue
            additions.add(factor.outcome)
            proof.append(ProofStep(factor.body_id, factor.outcome, factor.inputs, sweep))
        known.update(additions)
        frontier = additions
        new_objective = 0.0 if query.literal in known or query.literal.opposite() in known else 1.0
        if new_objective > objective:
            return _result(query, reality, "incomplete_equilibrium", 0.0, 0.0, tuple(proof), sweep, new_objective)
        objective = new_objective
        if not frontier:
            break
    pos = 1.0 if query.literal in known else 0.0
    neg = 1.0 if query.literal.opposite() in known else 0.0
    if pos and neg:
        disposition = "inconsistent"
    elif pos:
        disposition = "true"
    elif neg:
        disposition = "false"
    else:
        disposition = "unknown"
    residual = 0.0 if disposition != "unknown" else 1.0
    return _result(query, reality, disposition, pos, neg, tuple(proof), len(proof) and proof[-1].sweep or 0, residual)


def _result(query, reality, disposition, pos, neg, proof, sweeps, objective):
    label = disposition if disposition in {"true", "false"} else None
    state_hash = hash_json({"query": query.query_id, "positive": pos, "negative": neg, "disposition": disposition, "proof": [p.body_id for p in proof]})
    return FolioEquilibriumResult(query.query_id, disposition, label, pos, neg, objective, objective, sweeps, state_hash, reality.generation_hash, proof)
