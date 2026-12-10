"""Thin adapters for the approved Gate E/F engines and evidence."""

from dataclasses import asdict
from math import isclose
import json
from pathlib import Path

import streamlit as st

from ...analytics import statistics
from ...analytics.profiles import series
from ...forecasting.evaluation import evaluate_candidate, score
from ...forecasting.models import GRID
from ...scenarios.engine import run_scenario
from ...schema import REGION, sha
from .overview import verified_provider

SCORES = Path(__file__).resolve().parents[3] / "reports/gate-f/SCORES.json"
SCORES_SHA = "e0d8d8b052a374fccfe4c54ca09961d804f4cceb0916d9e09973167aa10596b4"


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def statistical(key, field, second, geo, periods, period, sector, second_sector):
    provider = verified_provider(key)
    args = dict(geo_id=geo, periods=periods, period=period)
    if second is not None:
        pair = dict(**args, x_sector=sector, y_sector=second_sector)
        return tuple(r.to_dict() for r in (
            statistics.correlation(provider, field, second, **pair),
            statistics.correlation(provider, field, second, method="Spearman", **pair),
            statistics.regression(provider, field, second, **pair),
        ))
    desc = statistics.descriptive(provider, field, sector=sector, **args)
    observed = series(provider, field, scope="regional" if geo == REGION else "provincial",
                      geo_ids=(geo,) if geo else None, periods=periods if period is None else (period,),
                      sector=sector)
    return desc.to_dict(), observed.to_dict()


def verified_evidence(key):
    payload = SCORES.read_bytes()
    if sha(payload) != SCORES_SHA:
        raise ValueError("Gate F evaluation artifact digest mismatch")
    evidence = json.loads(payload)
    metadata = verified_provider(key).metadata
    if any(evidence["provenance"][k] != metadata[k] for k in (
            "manifest_sha256", "generation_run_id", "simulation_seed", "scenario_id", "data_origin", "dataset_version")):
        raise ValueError("Gate F evaluation artifact does not match the baseline")
    return evidence["forecasts"]


@st.cache_data(ttl=1800, max_entries=14, show_spinner=False)
def forecast_diagnostics(key, geo, lead):
    evidence = verified_evidence(key)[geo]
    observed = series(verified_provider(key), "consumer_price_index",
                      scope="regional" if geo == REGION else "provincial", geo_ids=(geo,)).to_dict()
    values = {r["period"]: r["value"] for r in observed["records"]}
    rows = []
    detail = evidence["details"]
    selection = detail["selection"][str(lead)]
    for split in ("validation", "holdout"):
        for finalist in selection["finalists"].values():
            if finalist is None:
                continue
            model = next(m for m in GRID if m.describe() == finalist)
            points = evaluate_candidate(model, values, geo_id=geo, split=split, lead=lead)
            measured = asdict(score(points, split=split, lead=lead))
            approved = next(r for r in detail[f"{split}_scores"] if r["lead"] == lead
                            and all(r[k] == v for k, v in finalist.items()))
            for metric, value in measured.items():
                reference = approved[metric]
                # Linear algebra backends may round the same calculation differently.
                # Only the diagnostic comparison is tolerant; counts and selections stay exact.
                if metric in {"mae", "rmse"} and value is not None and reference is not None:
                    matches = isclose(value, reference, rel_tol=1e-10, abs_tol=1e-12)
                else:
                    matches = value == reference
                if not matches:
                    raise ValueError(f"Forecast diagnostics mismatch: {geo}, {lead}, {split}, "
                                     f"{finalist['model']}, {metric} ({value!r} vs {reference!r})")
            rows.extend(asdict(r) for r in points)
    return evidence, observed, rows


def scenario_results(key, geo, preset, duration, rates):
    """No shared cache for scenario output; the page owns applied session state."""
    provider = verified_provider(key)
    chosen = run_scenario(provider, geo, preset=preset, duration=duration, rates=rates).to_dict()
    baseline = chosen if preset == "baseline_reference" else run_scenario(
        provider, geo, duration=duration).to_dict()
    return chosen, baseline
