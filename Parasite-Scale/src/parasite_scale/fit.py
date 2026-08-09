"""Dependency-free descriptive fits for small local scaling series."""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class ScalingFit:
    response_metric: str
    selected_model: str
    coefficients: tuple[float, ...]
    local_elasticities: tuple[float, ...]
    aicc: float
    leave_one_out_rmse: float
    observed_minimum: float
    observed_maximum: float

    def payload(self) -> dict:
        return asdict(self)


def _design(name: str, x: np.ndarray) -> np.ndarray:
    if name == "constant":
        return np.ones((len(x), 1))
    if name == "linear":
        return np.column_stack((np.ones(len(x)), x))
    if name == "n_log_n":
        return np.column_stack((np.ones(len(x)), x * np.log(np.maximum(x, 1.0))))
    if name == "quadratic":
        return np.column_stack((np.ones(len(x)), x, x * x))
    raise ValueError(name)


def _fit_linear(design: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, float]:
    coefficients, *_ = np.linalg.lstsq(design, y, rcond=None)
    residual = float(np.sum((y - design @ coefficients) ** 2))
    return coefficients, residual


def _aicc(residual: float, count: int, parameters: int) -> float:
    residual = max(residual, 1e-300)
    base = count * math.log(residual / count) + 2 * parameters
    return base + (2 * parameters * (parameters + 1) / (count - parameters - 1)) if count > parameters + 1 else math.inf


def _loo(design: np.ndarray, y: np.ndarray) -> float:
    errors = []
    for index in range(len(y)):
        keep = np.arange(len(y)) != index
        coefficients, _ = _fit_linear(design[keep], y[keep])
        errors.append(float((y[index] - design[index] @ coefficients) ** 2))
    return math.sqrt(sum(errors) / len(errors))


def fit_scaling(points: list[float], values: list[float], metric: str) -> ScalingFit:
    if len(points) < 4 or len(points) != len(values) or min(points) < 0 or min(values) < 0:
        raise ValueError("INSUFFICIENT_LOCAL_FIT")
    x = np.asarray(points, dtype=float)
    y = np.asarray(values, dtype=float)
    candidates: list[tuple[str, np.ndarray, np.ndarray, float]] = []
    for name in ("constant", "linear", "n_log_n", "quadratic"):
        design = _design(name, x)
        coefficients, residual = _fit_linear(design, y)
        candidates.append((name, design, coefficients, _aicc(residual, len(y), design.shape[1])))
    if min(y) > 0 and min(x) > 0:
        design = np.column_stack((np.ones(len(x)), np.log(x)))
        coefficients, residual = _fit_linear(design, np.log(y))
        candidates.append(("power_law", design, coefficients, _aicc(residual, len(y), design.shape[1])))
        design = np.column_stack((np.ones(len(x)), x))
        coefficients, residual = _fit_linear(design, np.log(y))
        candidates.append(("exponential", design, coefficients, _aicc(residual, len(y), design.shape[1])))
    name, design, coefficients, score = min(candidates, key=lambda item: item[3])
    elasticities = tuple(
        0.0 if x[index] <= 0 or x[index + 1] <= 0 or y[index] <= 0 or y[index + 1] <= 0
        else float(math.log(y[index + 1] / y[index]) / math.log(x[index + 1] / x[index]))
        for index in range(len(x) - 1)
    )
    return ScalingFit(metric, name, tuple(float(item) for item in coefficients), elasticities, float(score), _loo(design, np.log(y) if name in {"power_law", "exponential"} else y), float(min(x)), float(max(x)))


def fit_with_uncertainty(points: list[float], samples: list[list[float]], metric: str, *, draws: int = 200) -> dict:
    """Bootstrap the same frozen model selection without external statistics."""
    medians = [float(np.median(values)) for values in samples]
    primary = fit_scaling(points, medians, metric)
    rng = random.Random(91773)
    selected: list[str] = []; coefficients: list[float] = []; loo: list[float] = []
    for _ in range(draws):
        resampled = [float(np.median([values[rng.randrange(len(values))] for _ in values])) for values in samples]
        candidate = fit_scaling(points, resampled, metric)
        selected.append(candidate.selected_model); coefficients.append(candidate.coefficients[-1]); loo.append(candidate.leave_one_out_rmse)
    stability = selected.count(primary.selected_model) / draws
    scale = max(medians) - min(medians)
    normalized_loo = primary.leave_one_out_rmse / max(scale, 1e-12)
    ordered = sorted(coefficients)
    return {"fit": primary.payload(), "coefficient_interval": [ordered[int(draws * .025)], ordered[int(draws * .975)]], "selection_stability": stability, "normalized_loo_error": normalized_loo, "stable_named_law": stability >= .60 and normalized_loo <= .20}
