"""Expanding-origin evaluation, frozen validation selection and future refit."""

from dataclasses import asdict
from math import fsum, sqrt

import numpy as np

from ..analytics.contracts import catalog_periods, finite, ordinal, period_at, result
from ..analytics.profiles import series
from ..schema import REGION, PROVINCES
from .contracts import Prediction, Score
from .models import GRID, ModelFailure, forecast

MONTHS = catalog_periods("monthly")
FREEZE = "2023-12"
HORIZONS = (1, 12)
FAMILIES = ("naive", "seasonal_naive", "ridge", "holt")
DISCLOSURE = "Hypothetical forecasts of simulated CPI, not real-world predictive accuracy."


def schedule(split, lead):
    if type(lead) is not int or lead not in HORIZONS or split not in ("validation", "holdout"):
        raise ValueError("Use validation/holdout and a lead of 1 or 12")
    years = {"2023"} if split == "validation" else {"2024", "2025"}
    pairs = [(period_at(ordinal(p) - lead, "monthly"), p) for p in MONTHS if p[:4] in years]
    return tuple((o, p) for o, p in pairs if split == "validation" or o >= FREEZE)


def _positive(value):
    return finite(value) and value > 0


def _predict(model, values, origin, steps):
    history = [values.get(p) for p in MONTHS[:MONTHS.index(origin) + 1]]
    if any(not _positive(v) for v in history):
        return None, "missing or invalid CPI in origin's historical prefix"
    try:
        return forecast(model, history, steps), None
    except (ModelFailure, np.linalg.LinAlgError, FloatingPointError, OverflowError) as exc:
        return None, str(exc)


def evaluate_candidate(model, values, *, geo_id, split, lead):
    rows = []
    for origin, target in schedule(split, lead):
        path, reason = _predict(model, values, origin, lead)
        actual = values.get(target)
        actual = float(actual) if _positive(actual) else None
        prediction = path[-1] if path is not None else None
        rows.append(Prediction(geo_id, split, model.name, dict(model.parameters), origin, target, lead,
                               prediction, actual, actual - prediction if None not in (actual, prediction) else None,
                               reason or ("missing or invalid target CPI" if actual is None else None)))
    return tuple(rows)


def score(rows, *, split, lead):
    errors = [r.residual for r in rows if r.residual is not None]
    n = len(errors)
    return Score(split, lead, len(rows), n, sum(r.prediction is None for r in rows),
                 sum(r.actual is None for r in rows), fsum(abs(e) for e in errors) / n if n else None,
                 sqrt(fsum(e * e for e in errors) / n) if n else None)


def choose(config_scores):
    """Only complete validation scores are eligible; never rank different samples."""
    complete = [(idx, item) for idx, item in enumerate(config_scores)
                if item[1].split == "validation" and item[1].expected_count > 0
                and item[1].scored_count == item[1].expected_count]
    if not complete:
        return None
    _, (model, _) = min(complete, key=lambda p: (
        p[1][1].mae, p[1][1].rmse, FAMILIES.index(p[1][0].name), p[0]))
    return model


def _future(model, values, geo_id):
    origin = MONTHS[-1]
    path, reason = _predict(model, values, origin, 24)
    return [Prediction(geo_id, "projection", model.name, dict(model.parameters), origin,
                       period_at(ordinal(origin) + lead, "monthly"), lead,
                       path[lead - 1] if path is not None else None, None, None, reason, lead > 12)
            for lead in range(1, 25)]


def run_forecast(provider, geo_id):
    """Run all configurations on validation, then locked family finalists on holdout."""
    if geo_id not in (REGION, *PROVINCES):
        raise ValueError("Select exactly one approved geography")
    scope = "regional" if geo_id == REGION else "provincial"
    observed = series(provider, "consumer_price_index", scope=scope, geo_ids=[geo_id])
    values = {r["period"]: r["value"] for r in observed.records}
    validation_scores, holdout_scores, selections, failures = [], [], {}, []
    rows, best, frozen = [], {}, {}
    for lead in HORIZONS:
        configs = []
        for model in GRID:
            points = evaluate_candidate(model, values, geo_id=geo_id, split="validation", lead=lead)
            metrics = score(points, split="validation", lead=lead)
            configs.append((model, metrics))
            validation_scores.append({**model.describe(), **asdict(metrics), "geo_id": geo_id})
            rows.extend(points)
        best[lead] = choose(configs)
        finalists = {family: choose([(m, s) for m, s in configs if m.name == family])
                     for family in FAMILIES}
        frozen[lead] = finalists
        selections[str(lead)] = {"winner": best[lead].describe() if best[lead] else None,
                                 "finalists": {f: m.describe() if m else None for f, m in finalists.items()}}
    # Freeze both winners and all family hyperparameters before any holdout scoring.
    comparisons = {}
    for lead, finalists in frozen.items():
        complete = {}
        for family, model in finalists.items():
            if model is None:
                failures.append(f"{family} lead {lead}: no complete validation configuration")
                continue
            points = evaluate_candidate(model, values, geo_id=geo_id, split="holdout", lead=lead)
            metrics = score(points, split="holdout", lead=lead)
            holdout_scores.append({**model.describe(), **asdict(metrics), "geo_id": geo_id})
            rows.extend(points)
            if metrics.scored_count == metrics.expected_count:
                complete[family] = metrics
        comparison = {"complex_models_beating_both_baselines_on_mae": [],
                      "comparable": all(f in complete for f in FAMILIES[:2])}
        if comparison["comparable"]:
            baseline_mae = min(complete[f].mae for f in FAMILIES[:2])
            comparison["complex_models_beating_both_baselines_on_mae"] = [
                f for f in FAMILIES[2:] if f in complete and complete[f].mae < baseline_mae]
        comparisons[str(lead)] = comparison
    if best[12] is not None:
        rows.extend(_future(best[12], values, geo_id))
    else:
        failures.append("No validation-selected twelve-month model; future projection unavailable")
    bad = [r for r in rows if r.reason]
    failures.extend(sorted({r.reason for r in bad}))
    return result(
        provider, "expanding-origin synthetic CPI forecast", [asdict(r) for r in rows],
        requested={"geo_id": geo_id, "leads": HORIZONS, "future_months": 24},
        returned={"validation_targets": {str(h): len(schedule("validation", h)) for h in HORIZONS},
                  "holdout_targets": {str(h): len(schedule("holdout", h)) for h in HORIZONS},
                  "future_predictions": sum(r.split == "projection" and r.prediction is not None for r in rows)},
        unit="CPI index points", grain=("geo_id", "split", "model", "parameters", "origin", "target", "lead"),
        price_basis="2018 annual mean = 100", reasons=failures,
        usable=any(r.prediction is not None for r in rows),
        details={"disclosure": DISCLOSURE, "freeze_period": FREEZE, "selection": selections,
                 "holdout_baseline_comparison": comparisons,
                 "validation_scores": validation_scores, "holdout_scores": holdout_scores,
                 "failed_predictions": sum(r.prediction is None for r in rows),
                 "missing_evaluation_actuals": sum(r.actual is None and r.split != "projection" for r in rows)})
