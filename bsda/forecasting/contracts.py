"""Forecast row and score contracts for the shared analytics envelope."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Prediction:
    geo_id: str
    split: str
    model: str
    parameters: dict[str, float]
    origin: str
    target: str
    lead: int
    prediction: float | None
    actual: float | None
    residual: float | None
    reason: str | None = None
    beyond_evaluated_horizon: bool = False


@dataclass(frozen=True)
class Score:
    split: str
    lead: int
    expected_count: int
    scored_count: int
    failed_predictions: int
    missing_actuals: int
    mae: float | None
    rmse: float | None
