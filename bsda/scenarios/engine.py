"""Deterministic annual what-if scenarios, without regenerating the baseline."""

from dataclasses import asdict
from types import MappingProxyType

from ..analytics.contracts import finite, provenance, result
from ..schema import REGION, PROVINCES, canonical_json, sha
from .contracts import Assumptions, ScenarioPoint

ANCHOR_YEAR = 2025
ENGINE_VERSION = "1.0"
PRESETS = MappingProxyType({
    "baseline_reference": (5, 3, 4),
    "optimistic": (8, 2, 7),
    "slowdown": (2, 3, 2),
    "inflation_shock": (5, 10, 4),
    "recession": (-3, 3, -2),
})
BOUNDS = ((-5, 12), (0, 15), (-5, 15))
UNITS = {
    "real_gdp": "synthetic 2018 PHP",
    "nominal_family_income": "nominal PHP/family/year",
    "annual_cpi": "index (2018 annual mean = 100)",
    "real_family_income": "synthetic 2018 PHP/family/year",
    "purchasing_power_2025_php": "synthetic 2025 PHP/family/year",
}


def normalize(preset, duration, rates):
    if type(duration) is not int or not 1 <= duration <= 10:
        raise ValueError("Scenario duration must be an integer between 1 and 10")
    if preset == "custom":
        if rates is None:
            raise ValueError("Custom scenarios require three rates")
        if not isinstance(rates, (list, tuple)) or len(rates) != len(BOUNDS):
            raise ValueError("Supply GDP, inflation and nominal income rates in that order")
    elif preset in PRESETS and rates is None:
        rates = PRESETS[preset]
    else:
        raise ValueError("Select an approved preset or explicit custom rates")
    values = []
    for v, (lo, hi) in zip(rates, BOUNDS, strict=True):
        if type(v) not in (int, float) or not lo <= v <= hi:
            raise ValueError(f"Scenario rate must be finite and in [{lo}, {hi}] percent")
        values.append(float(v) + 0.0)
    return Assumptions(*values, duration)


def run_scenario(provider, geo_id, *, preset="baseline_reference", duration=5, rates=None):
    if geo_id not in (REGION, *PROVINCES):
        raise ValueError("Select exactly one approved geography")
    origin = provenance(provider)
    parent = origin["generation_run_id"]
    assumptions = asdict(normalize(preset, duration, rates))
    fingerprint = sha(canonical_json({"parent_run_id": parent, "geo_id": geo_id, "anchor_year": ANCHOR_YEAR,
                                      "engine_version": ENGINE_VERSION, "preset": preset,
                                      "assumptions": assumptions}))
    request = {"geo_id": geo_id, "anchor_year": ANCHOR_YEAR, "preset": preset, "assumptions": assumptions}
    options = {"requested": request, "grain": ("geo_id", "projection_scenario_id", "year"),
               "details": {"parent_run_id": parent, "scenario_id": fingerprint, "units": dict(UNITS),
                           "engine_version": ENGINE_VERSION, "assumptions": assumptions,
                           "disclosure": "Hypothetical synthetic what-if; constant rates, not a forecast.",
                           "real_income_method": "Preserve stored real income and compound (1+w)/(1+i)."}}
    scope = "regional" if geo_id == REGION else "provincial"
    selection = provider.query("socioeconomic_indicators", scope=scope, geo_ids=[geo_id], years=[ANCHOR_YEAR])
    fields = ("real_gdp", "average_family_income", "annual_average_cpi", "real_family_income")
    if len(selection.records) != 1 or not all(
        finite(selection.records[0].get(f)) and selection.records[0][f] > 0 for f in fields
    ):
        return result(provider, "synthetic what-if scenario", [], reasons=("missing or invalid 2025 anchors",),
                      **options)
    y0, a0, c0, r0 = (selection.records[0][f] for f in fields)
    g, i, w = (assumptions[f] / 100 for f in (
        "real_gdp_growth_percent", "inflation_percent", "nominal_income_growth_percent"))
    ratio = (1 + w) / (1 + i)
    points = [
        ScenarioPoint(geo_id, ANCHOR_YEAR + h, h, "historical_anchor" if h == 0 else "scenario_projection",
                      parent, fingerprint, y0 * (1 + g)**h, a0 * (1 + w)**h, c0 * (1 + i)**h,
                      r0 * ratio**h, a0 * ratio**h)
        for h in range(duration + 1)
    ]
    return result(provider, "synthetic what-if scenario", [asdict(p) for p in points],
                  returned={"years": [p.year for p in points]}, **options)
