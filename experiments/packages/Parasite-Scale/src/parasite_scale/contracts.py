"""Stable evidence records for the local, bounded scaling campaign."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RuntimeObservation:
    case_id: str; axis_id: str; scale_point: int; repetition: int
    disposition: str; semantic_result_hash: str; certificate_hash: str; state_hash: str
    wall_ns: int; cpu_ns: int; peak_rss_bytes: int; bytes_read: int; bytes_written: int
    compiled_bytes: int; factors_scanned: int; compatible_factors: int; optimizer_sweeps: int
    verification_ns: int; decoder_ns: int; failure_codes: tuple[str, ...] = ()

    def payload(self) -> dict: return asdict(self)


@dataclass(frozen=True, slots=True)
class AxisScalingResult:
    axis_id: str; observed_range: tuple[int, int]; response_metric: str; selected_law: str
    coefficients: tuple[float, ...]; bootstrap_interval: tuple[float, float] | None
    selection_stability: float; normalized_loo_error: float; adjacent_elasticities: tuple[float, ...]
    largest_safe_point: int | None; first_coverage_failure: int | None; first_compute_failure: int | None
    extrapolation_boundary: int; classification: str

    def payload(self) -> dict: return asdict(self)


class ScalingExperiment(Protocol):
    """The narrow per-axis contract; workers never receive evaluator gold."""
    def build_public_cases(self): ...
    def build_evaluator_gold(self): ...
    def execute_public_case(self, case): ...
    def independently_evaluate(self, prediction, gold): ...
    def collect_resources(self): ...
    def classify(self, evaluations): ...
