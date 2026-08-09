"""Frozen S-series axis definitions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AxisSpec:
    experiment_id: str
    slug: str
    title: str
    points: tuple[int, ...]
    mode: str = "equilibrium"
    serial: bool = False


AXES = (
    AxisSpec("S1", "compiler-input", "Compiler Input Scaling Law", (4, 16, 64, 128, 256), "compiler", True),
    AxisSpec("S2", "field-size", "Persistent Field-Size Scaling Law", (32, 64, 128, 256, 512), "field", True),
    AxisSpec("S3", "reality-partition", "Reality-Partition Scaling Law", (1, 2, 4, 8, 16), "reality"),
    AxisSpec("S4", "topology-density", "Topology-Density Scaling Law", (1, 2, 4, 8, 16), "density"),
    AxisSpec("S5", "active-frontier", "Active-Frontier Scaling Law", (32, 64, 128, 256, 512), "frontier"),
    AxisSpec("S6", "relational-depth", "Relational-Depth Scaling Law", (1, 5, 10, 15, 20), "depth"),
    AxisSpec("S7", "branching-pressure", "Branching-Pressure Scaling Law", (1, 2, 4, 8, 16), "branching"),
    AxisSpec("S8", "contradiction-density", "Contradiction-Density Scaling Law", (0, 2, 4, 8, 16), "contradiction"),
    AxisSpec("S9", "policy-composition", "Reasoning-Policy Composition Scaling Law", (0, 1, 2, 3, 4), "policy"),
    AxisSpec("S10", "equilibrium-dynamics", "Equilibrium-Dynamics and Cycle-Boundary Scaling Law", (0, 2, 4, 8, 16), "cycle"),
    AxisSpec("S11", "update-lifecycle", "Incremental-Update and Lifecycle Scaling Law", (1, 4, 16, 64, 128), "update", True),
    AxisSpec("S12", "verification-certificate", "Verification and Certificate Scaling Law", (1, 5, 10, 15, 20), "verification"),
    AxisSpec("S13", "tenant-concurrency", "Tenant-Concurrency and Isolation Scaling Law", (1, 2, 3, 4), "concurrency", True),
    AxisSpec("S14", "decoder-realization", "Decoder Realization Scaling Law", (0, 4, 16, 64, 128), "decoder"),
    AxisSpec("S15", "compute-economics", "Compute, Memory, I/O and Economics Scaling Law", (1, 2, 3, 4), "economics"),
    AxisSpec("S16", "universal-surface", "Universal Multidimensional Scaling Surface", tuple(range(1, 33)), "universal", True),
)


def get_axis(value: str) -> AxisSpec:
    token = value.lower().replace("_", "-")
    for axis in AXES:
        if token in {axis.experiment_id.lower(), axis.slug, f"s{int(axis.experiment_id[1:]):02d}"}:
            return axis
    raise ValueError(f"UNKNOWN_AXIS:{value}")
