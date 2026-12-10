"""Deterministic models; every call receives only the origin's observed prefix."""

from dataclasses import dataclass
from itertools import product

import numpy as np


@dataclass(frozen=True)
class Model:
    name: str
    parameters: tuple[tuple[str, float], ...] = ()

    def describe(self):
        return {"model": self.name, "parameters": dict(self.parameters)}


NAIVE = Model("naive")
SEASONAL = Model("seasonal_naive")
GRID = (
    NAIVE, SEASONAL,
    *(Model("ridge", (("alpha", a),)) for a in (0.01, 0.1, 1.0, 10.0)),
    *(Model("holt", (("alpha", a), ("beta", b), ("phi", p)))
      for a, b, p in product((0.2, 0.5, 0.8), (0.1, 0.3), (0.9, 0.98))),
)


class ModelFailure(ValueError):
    """An expected inability to fit or predict from the supplied data."""


def features(lag1, lag12, month_index):
    angle = (month_index % 12) * (2 * np.pi / 12)
    return np.array([lag1, lag12, np.sin(angle), np.cos(angle)], dtype=np.float64)


@dataclass(frozen=True)
class RidgeState:
    mean: np.ndarray
    scale: np.ndarray
    coefficient: np.ndarray
    intercept: float

    def predict(self, row):
        return float(self.intercept + ((row - self.mean) / self.scale) @ self.coefficient)


def fit_ridge(history, start_month, alpha):
    """Fit standardized lag and month features with an unpenalized intercept."""
    if len(history) < 14 or not np.isfinite(alpha) or alpha <= 0:
        raise ModelFailure("Ridge needs at least 14 contiguous observations and positive alpha")
    x = np.array([features(history[t - 1], history[t - 12], start_month + t)
                  for t in range(12, len(history))])
    y = np.asarray(history[12:], dtype=np.float64)
    mean, scale = x.mean(axis=0), x.std(axis=0, ddof=0)
    scale = np.where(scale > 0, scale, 1.0)
    z = (x - mean) / scale
    intercept = float(y.mean())
    coefficient = np.linalg.solve(z.T @ z + alpha * np.eye(z.shape[1]), z.T @ (y - intercept))
    return RidgeState(mean, scale, coefficient, intercept)


def holt_path(history, steps, alpha, beta, phi):
    if len(history) < 2 or not (0 < alpha <= 1 and 0 < beta <= 1 and 0 < phi <= 1):
        raise ModelFailure("Holt needs two observations and valid smoothing parameters")
    level, trend = history[0], history[1] - history[0]
    for actual in history[1:]:
        next_level = alpha * actual + (1 - alpha) * (level + phi * trend)
        trend = beta * (next_level - level) + (1 - beta) * phi * trend
        level = next_level
    return [float(level + trend * sum(phi ** j for j in range(1, h + 1))) for h in range(1, steps + 1)]


def forecast(model, history, steps, *, start_month=0):
    """Return a complete path or report a failure; never borrow later observations."""
    if type(steps) is not int or steps < 1:
        raise ValueError("Steps must be a positive integer")
    observed = np.asarray(history, dtype=np.float64)
    if observed.ndim != 1 or not observed.size or not np.all(np.isfinite(observed) & (observed > 0)):
        raise ModelFailure("Missing, invalid or nonpositive CPI history")
    params = dict(model.parameters)
    if model.name == "naive":
        values = [float(observed[-1])] * steps
    elif model.name == "seasonal_naive":
        if len(observed) < 12:
            raise ModelFailure("Seasonal naive requires 12 observations")
        values = [float(observed[-12 + (h % 12)]) for h in range(steps)]
    elif model.name == "ridge":
        state = fit_ridge(observed, start_month, **params)
        sequence = list(observed)
        for _ in range(steps):
            guess = state.predict(features(sequence[-1], sequence[-12], start_month + len(sequence)))
            if not np.isfinite(guess) or guess <= 0:
                raise ModelFailure("Ridge produced a nonfinite or nonpositive CPI")
            sequence.append(guess)
        values = sequence[-steps:]
    elif model.name == "holt":
        values = holt_path(observed, steps, **params)
    else:
        raise ValueError(f"Unknown model: {model.name}")
    if not all(np.isfinite(v) and v > 0 for v in values):
        raise ModelFailure("Model produced a nonfinite or nonpositive CPI")
    return values
