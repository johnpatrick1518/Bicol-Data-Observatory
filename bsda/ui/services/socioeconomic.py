"""Gate H3 data adapter: selections and presentation groupings, not analytical formulas."""

import streamlit as st

from ...analytics.comparison import provincial_comparison
from ...analytics.profiles import series
from ...analytics.trends import change
from ...schema import MONTHS, NAMES, REGION, SECTORS, YEARS, file_hash
from ...storage import MANIFEST, PUBLISHED
from .overview import verified_provider

KPIS = {
    "demographics": ("population", "population_growth_rate", "population_density", "household_count",
                     "average_household_size", "urban_population_share"),
    "poverty_income": ("poverty_incidence_families", "poverty_incidence_population",
                       "annual_per_capita_poverty_threshold", "food_threshold", "average_family_income",
                       "real_family_income"),
    "economy": ("nominal_gdp", "real_gdp", "economic_growth_rate", "gdp_per_capita"),
    "labor": ("employment_rate", "unemployment_rate", "underemployment_rate", "labor_force_participation_rate"),
}
TREND_FIELDS = {
    "demographics": ("population", "average_household_size", "urban_population"),
    "poverty_income": ("poverty_incidence_families", "poverty_incidence_population",
                       "average_family_income", "real_family_income"),
    "economy": ("nominal_gdp", "real_gdp", "annual_average_inflation_rate"),
    "labor": ("employment_rate", "unemployment_rate"),
}
MONTHLY = ("consumer_price_index", "food_price_index", "monthly_inflation_rate", "annual_inflation_rate")


def load_domain(provider, domain, area, year, month=None, sector=None):
    if domain not in KPIS or area not in NAMES or type(year) is not int or year not in YEARS:
        raise ValueError("Choose a compatible domain, area and reference year.")
    if domain == "economy":
        if type(month) is not int or month not in MONTHS or sector not in SECTORS:
            raise ValueError("Choose an economic sector and a month in the selected year.")
    elif month is not None or sector is not None:
        raise ValueError("Monthly and sector filters are available only for Economic Intelligence.")

    def get(field, periods=None, sector=None):
        return series(provider, field, **scope, periods=periods, sector=sector).to_dict()

    scope = {"scope": "regional" if area == REGION else "provincial", "geo_ids": (area,)}
    data = {"kpis": {f: get(f, (year,)) for f in KPIS[domain]},
            "trends": {f: get(f) for f in TREND_FIELDS[domain]}}
    if domain in ("demographics", "labor"):
        fields = ("population",) if domain == "demographics" else ("employment_rate", "unemployment_rate")
        data["comparison"] = {f: provincial_comparison(provider, f, period=year, direction="descending").to_dict()
                              for f in fields}
    if domain == "poverty_income":
        data["budget"] = {f: get(f, (year,)) for f in (
            "average_family_income", "average_family_expenditure", "average_family_savings")}
    if domain == "economy":
        data["sectors"] = get("sector_share", (year,))
        data["sector_trend"] = get("real_sector_output", sector=sector)
        data["monthly"] = {f: get(f, tuple(f"{year}-{m:02}" for m in MONTHS)) for f in MONTHLY}
        data["monthly_snapshot"] = {f: get(f, (f"{year}-{month:02}",)) for f in MONTHLY}
        data["annual_inflation"] = get("annual_average_inflation_rate", (year,))
    if domain == "labor":
        data["composition"] = {f: get(f, (year,)) for f in (
            "employed_population", "unemployed_population", "underemployed_population")}
        data["change"] = change(provider, "unemployment_rate", **scope, periods=(year,),
                                kind="percentage_point").to_dict()
    return data


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def _cached(manifest_sha256, domain, area, year, month, sector):
    return load_domain(verified_provider(manifest_sha256), domain, area, year, month, sector)


def domain_results(domain, area, year, month=None, sector=None):
    return _cached(file_hash(PUBLISHED / MANIFEST), domain, area, year, month, sector)
