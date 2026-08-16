from __future__ import annotations

import hashlib
import math
from collections import defaultdict, deque

from .contracts import BacktrackingAttempt, Field, Query, Result, Step, digest
from .policy import compile_policy, policy_hash

EPSILON = 1e-12
STATE_TOLERANCE = 1e-10
RESIDUAL_TOLERANCE = 1e-10
MAX_BACKTRACKS = 20


def _acyclic(field: Field):
    ids = {a.atom_id for a in field.atoms}; out = defaultdict(set); indegree = dict.fromkeys(ids, 0)
    for f in field.factors:
        for src, _pol in f.inputs:
            if f.outcome[0] not in out[src]:
                out[src].add(f.outcome[0]); indegree[f.outcome[0]] += 1
    q = deque(sorted(k for k, v in indegree.items() if v == 0)); seen = 0
    while q:
        item = q.popleft(); seen += 1
        for dst in sorted(out[item]):
            indegree[dst] -= 1
            if indegree[dst] == 0: q.append(dst)
    if seen != len(ids): raise ValueError("CYCLE_UNSUPPORTED")


def _policy(query):
    return dict(compile_policy(query.policy))


def _state_hash(pos, neg, factors):
    return hashlib.sha256(repr((tuple(sorted(pos.items())), tuple(sorted(neg.items())), tuple(sorted(factors.items())))).encode()).hexdigest()


def _objective(pos, neg, fac, clamps):
    # Signed energy: reward supported activation, penalize unsupported state.
    value = sum((v - 1.0) ** 2 for v in fac.values()) + sum((v - 1.0) ** 2 for v in pos.values() if v > 0)
    value += sum(v * v for v in neg.values())
    value += sum((pos[a] - 1.0) ** 2 for a in clamps)
    return value - 2.0 * (sum(pos.values()) + sum(neg.values()))


def optimize(field: Field, query: Query, *, maximum_iterations: int = 4096) -> Result:
    if query.target not in {a.atom_id for a in field.atoms}: raise ValueError("QUERY_TARGET_MISSING")
    _acyclic(field)
    before_hash = field.field_hash
    policy = _policy(query); p_hash = policy_hash(query.policy)
    source_multiplier = float(policy["source_multiplier"]); path_decay = float(policy["path_decay"])
    conjunction = policy["conjunction_mode"]
    clamps = {(a, p) for a, p in query.assumptions}
    for c in field.clamps: clamps.add((c.atom_id, c.polarity))
    pos = {a.atom_id: (1.0 if (a.atom_id, 1) in clamps else 0.0) for a in field.atoms}
    neg = {a.atom_id: (1.0 if (a.atom_id, -1) in clamps else 0.0) for a in field.atoms}
    fvals = {f.factor_id: 0.0 for f in field.factors}; trajectory = []; supports = defaultdict(list)
    prior = math.inf; residual = math.inf
    for iteration in range(maximum_iterations):
        target_f = {}
        for f in field.factors:
            vals = [pos[a] if pol > 0 else neg[a] for a, pol in f.inputs]
            if f.operator == "if_any_then" or conjunction == "quorum": base = max(vals) if vals else 0.0
            else: base = min(vals) if vals else 0.0
            target_f[f.factor_id] = max(0.0, min(1.0, base * f.weight * source_multiplier * (path_decay ** iteration)))
        target_pos = dict(pos); target_neg = dict(neg)
        for f in field.factors:
            atom, pol = f.outcome
            target = target_f[f.factor_id]
            target_map = target_pos if pol > 0 else target_neg
            target_map[atom] = max(target_map[atom], target)
            if target >= 0.5: supports[(atom, pol)].append(f.factor_id)
        new_obj = _objective(target_pos, target_neg, target_f, {a for a, p in clamps if p > 0})
        old_obj = _objective(pos, neg, fvals, {a for a, p in clamps if p > 0})
        attempts = [BacktrackingAttempt(1.0, new_obj, new_obj <= old_obj + STATE_TOLERANCE)]
        if new_obj > old_obj + STATE_TOLERANCE:
            break
        state_delta = max([abs(target_pos[k]-pos[k]) for k in pos] + [abs(target_neg[k]-neg[k]) for k in neg] + [0.0])
        factor_delta = max([abs(target_f[k]-fvals[k]) for k in fvals] + [0.0])
        residual = max(state_delta, factor_delta)
        pos, neg, fvals = target_pos, target_neg, target_f
        trajectory.append(Step(iteration, new_obj, residual, state_delta, factor_delta, 1.0, tuple(attempts), _state_hash(pos, neg, fvals)))
        if residual <= RESIDUAL_TOLERANCE and abs(prior-new_obj) <= RESIDUAL_TOLERANCE: break
        prior = new_obj
    atom_states = tuple((a.atom_id, pos[a.atom_id], neg[a.atom_id]) for a in sorted(field.atoms, key=lambda x:x.atom_id))
    target_pol = query.polarity; activation = pos[query.target] if target_pol > 0 else neg[query.target]; opposing = neg[query.target] if target_pol > 0 else pos[query.target]
    margin = float(policy["alternative_margin"]); candidates = activation >= 0.5 and activation - opposing > margin
    disposition = "candidate" if candidates else ("inconsistent" if activation >= 0.5 and opposing >= 0.5 else "unknown")
    selected = query.target if disposition == "candidate" else None
    support = tuple(sorted(supports[(query.target, target_pol)]))
    cert = digest((selected, support, atom_states, tuple(sorted(fvals.items()))))
    return Result(disposition, selected, atom_states, tuple(sorted(fvals.items())), tuple(trajectory), trajectory[-1].objective if trajectory else math.inf, residual, support, tuple((s, target_pol) for s in support), before_hash, field.field_hash, p_hash, cert)
