from __future__ import annotations

import statistics
import time

from parasite_v051.energy import optimize
from parasite_v051.reference import solve

from .corpus import build_capacity_cases, build_long_chain


def evaluate_case(case, independent=True):
    started = time.perf_counter()
    result = optimize(case.field, case.query, maximum_iterations=max(512, case.depth * 8))
    # The independent replay must have enough layers to reach the requested
    # endpoint; the historical harness used a fixed floor plus the case depth.
    reference = solve(case.field, case.query, maximum_layers=max(1000, case.depth + 2)) if independent else result
    return {
        "case_id": case.case_id, "family": case.family, "depth": case.depth,
        "disposition": result.disposition, "selected": result.selected,
        "accuracy": result.disposition == reference.disposition and result.selected == reference.selected,
        "state_agreement": result.atom_states == reference.atom_states,
        "objective_agreement": abs(result.objective-reference.objective) <= 1e-10,
        "accepted_objective_increases": any(step.objective > prior.objective + 1e-10 for prior, step in zip(result.trajectory, result.trajectory[1:])),
        "sweeps": len(result.trajectory), "latency_ms": (time.perf_counter()-started)*1000,
        "field_hash_before": result.field_hash_before, "field_hash_after": result.field_hash_after,
        "certificate_hash": result.certificate_hash,
    }

def run_capacity(cases=None):
    rows = [evaluate_case(case) for case in (build_capacity_cases() if cases is None else cases)]
    by_family = {}
    for family in sorted({row["family"] for row in rows}):
        subset = [row for row in rows if row["family"] == family]
        safe = [row["depth"] for row in subset if row["accuracy"] and row["state_agreement"] and row["objective_agreement"] and not row["accepted_objective_increases"]]
        by_family[family] = max(safe, default=0)
    return {"cases": rows, "count": len(rows), "accuracy": sum(r["accuracy"] for r in rows)/len(rows), "state_agreement": sum(r["state_agreement"] for r in rows)/len(rows), "objective_agreement": sum(r["objective_agreement"] for r in rows)/len(rows), "family_capacity": by_family, "general_safe_depth": min(by_family.values()), "latency_ms": {"median": statistics.median(r["latency_ms"] for r in rows), "p95": sorted(r["latency_ms"] for r in rows)[max(0, int(len(rows)*.95)-1)]}}

def run_long_chains():
    return [evaluate_case(build_long_chain(depth)) for depth in (512, 768, 1024)]
