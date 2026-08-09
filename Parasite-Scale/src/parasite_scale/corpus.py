"""Frozen, axis-specific public workloads and evaluator-only expectations."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from .axes import AxisSpec


@dataclass(frozen=True, slots=True)
class ScaleCase:
    case_id: str
    axis: str
    point: int
    variant: int
    depth: int
    factors: int
    realities: int
    degree: int
    compatible: int
    branches: int
    opposing_sources: int
    policy_instructions: int
    cycle_size: int
    update_batch: int
    certificate_depth: int
    clients: int
    bundle_entries: int

    def public(self) -> dict:
        return asdict(self)


def _identifier(axis: AxisSpec, point: int, variant: int) -> str:
    return hashlib.sha256(f"s-series/1:{axis.experiment_id}:{point}:{variant}".encode()).hexdigest()[:24]


def _case(axis: AxisSpec, point: int, variant: int) -> ScaleCase:
    values = {"depth": 10, "factors": 256, "realities": 1, "degree": 1, "compatible": 256, "branches": 1, "opposing_sources": 0, "policy_instructions": 0, "cycle_size": 0, "update_batch": 0, "certificate_depth": 10, "clients": 1, "bundle_entries": 0}
    if axis.experiment_id == "S1": values.update(factors=point)
    elif axis.experiment_id == "S2": values.update(factors=point, compatible=32)
    elif axis.experiment_id == "S3": values.update(realities=point, factors=32, compatible=32)
    elif axis.experiment_id == "S4": values.update(degree=point, factors=256, compatible=256)
    elif axis.experiment_id == "S5": values.update(factors=512, compatible=point)
    elif axis.experiment_id == "S6": values.update(depth=point, factors=256, compatible=256, certificate_depth=point)
    elif axis.experiment_id == "S7": values.update(branches=point, depth=10, factors=256)
    elif axis.experiment_id == "S8": values.update(opposing_sources=point)
    elif axis.experiment_id == "S9": values.update(policy_instructions=point, depth=20, factors=64)
    elif axis.experiment_id == "S10": values.update(cycle_size=point)
    elif axis.experiment_id == "S11": values.update(update_batch=point, factors=256)
    elif axis.experiment_id == "S12": values.update(certificate_depth=point, depth=point)
    elif axis.experiment_id == "S13": values.update(clients=point)
    elif axis.experiment_id == "S14": values.update(bundle_entries=point)
    elif axis.experiment_id == "S15": values.update(clients=point)
    return ScaleCase(_identifier(axis, point, variant), axis.experiment_id, point, variant, **values)


def build_cases(axis: AxisSpec, *, cases_per_point: int = 8) -> tuple[list[dict], list[dict]]:
    public, gold = [], []
    for point in axis.points:
        for variant in range(cases_per_point):
            case = _case(axis, point, variant)
            public.append(case.public())
            # These expectations are intentionally generated independently of
            # runtime execution.  The axis-specific evaluator also checks the
            # returned certificate/status, rather than trusting this label.
            disposition = "incomplete_equilibrium" if case.cycle_size else "candidate"
            if axis.experiment_id == "S1":
                # Two valid compiler modalities and one fail-closed supplied
                # conversation boundary per point.
                disposition = "quarantine" if variant % 3 == 2 else "accept"
            gold.append({"case_id": case.case_id, "disposition": disposition, "depth": case.depth, "safe": True})
    return public, gold
