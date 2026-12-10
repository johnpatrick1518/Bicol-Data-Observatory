"""Regional KPIs and scoped domain profiles."""

from .catalog import INDICATORS
from .contracts import coverage, indicator_result, observations, result

DOMAINS = {
    "demographics": ("demographics",),
    "poverty_income": ("poverty", "income"),
    "economy": ("economy", "economic_sectors"),
    "employment": ("employment",),
    "prices": ("inflation", "socioeconomic_indicators"),
}
OVERVIEW = ("population", "poverty_incidence_families", "real_family_income", "nominal_gdp", "real_gdp",
            "economic_growth_rate", "unemployment_rate", "annual_average_cpi", "annual_average_inflation_rate")


def series(provider, indicator, *, scope, geo_ids=None, periods=None, sector=None):
    spec, rows, requested, reasons = observations(provider, indicator, scope=scope, geo_ids=geo_ids,
                                                   periods=periods, sector=sector)
    return indicator_result(provider, "stored observations", spec, rows, requested, reasons,
                            details={"indicator": spec.id, "denominator": spec.denominator} if spec else {})


def _profile(provider, indicators, scope, geo_ids, periods_by_frequency, label):
    rows, missing, requested = [], [], {}
    for f in indicators:
        spec = INDICATORS[f]
        args = periods_by_frequency.get(spec.frequency)
        item = series(provider, f, scope=scope, geo_ids=geo_ids, periods=args)
        requested[spec.frequency] = item.requested["periods"]
        rows.extend({**r, "label": spec.label, "unit": spec.unit, "price_basis": spec.price_basis,
                     "frequency": spec.frequency, "denominator": spec.denominator}
                    for r in item.records)
        missing.extend(f"{f}: {reason}" for reason in item.reasons)
    return result(provider, label, rows, requested={"scope": scope, "geo_ids": geo_ids, "periods": requested},
                  returned=coverage(rows), grain=("geo_id", "period", "indicator", "sector?"),
                  reasons=missing, usable=any(r["value"] is not None for r in rows))


def overview(provider, year=2025):
    return _profile(provider, OVERVIEW, "regional", ("BICOL",), {"annual": (year,)}, "regional overview KPIs")


def domain_profile(provider, domain, *, scope="regional", geo_ids=None, years=None, months=None):
    if domain not in DOMAINS:
        raise ValueError("Unknown analytics domain")
    if months is not None and domain != "prices":
        raise ValueError("Monthly periods are only available for the prices profile")
    if any(isinstance(value, (str, bytes, dict)) for value in (geo_ids, years, months)):
        raise ValueError("Provide collections for geographic IDs and periods")
    indicators = tuple(f for f, spec in INDICATORS.items() if spec.table in DOMAINS[domain])
    return _profile(provider, indicators, scope, tuple(geo_ids) if geo_ids is not None else None,
                    {"annual": tuple(years) if years is not None else None,
                     "monthly": tuple(months) if months is not None else None}, f"{domain} profile")
