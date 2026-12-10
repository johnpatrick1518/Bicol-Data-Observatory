"""Indicator definitions; consolidated aliases do not count twice."""

from dataclasses import dataclass
from types import MappingProxyType

from ..provider import unit
from ..schema import KEYS, JOIN, TYPES, VERSION


@dataclass(frozen=True)
class Indicator:
    id: str
    label: str
    table: str
    field: str
    unit: str
    denominator: str | None
    frequency: str
    grain: tuple[str, ...]
    price_basis: str | None
    start: str | None
    end: str | None
    levels: tuple[str, ...] = ("region", "province")
    dataset_version: str = VERSION


DENOMINATORS = {
    "population_growth_rate": "previous calendar year's population",
    "population_density": "synthetic land area",
    "average_household_size": "households",
    "urban_population_share": "total population",
    "poverty_incidence_families": "families",
    "poverty_incidence_population": "total population",
    "annual_per_capita_poverty_threshold": "person/year",
    "food_threshold": "person/year",
    "average_family_income": "family/year",
    "average_family_expenditure": "family/year",
    "average_family_savings": "family/year",
    "real_family_income": "family/year",
    "savings_rate": "average nominal family income",
    "economic_growth_rate": "previous calendar year's real GDP",
    "sector_growth_rate": "previous calendar year's real sector output",
    "gdp_per_capita": "total population",
    "gdp_deflator": "real GDP",
    "sector_share": "nominal GDP",
    "employment_rate": "labor force",
    "unemployment_rate": "labor force",
    "underemployment_rate": "employed persons",
    "labor_force_participation_rate": "working-age population",
    "monthly_inflation_rate": "previous calendar month's CPI",
    "annual_inflation_rate": "same calendar month of prior year's CPI",
    "annual_average_inflation_rate": "prior calendar year's annual mean CPI",
}
LABELS = {
    "annual_inflation_rate": "Monthly year-over-year CPI inflation",
    "monthly_inflation_rate": "Month-over-month CPI inflation",
    "annual_average_inflation_rate": "Annual-average CPI inflation",
    "gdp_per_capita": "Nominal GDP per person",
    "economic_growth_rate": "Real GDP growth",
    "sector_growth_rate": "Real sector output growth",
    "sector_share": "Nominal sector share",
    "land_area_km2": "Synthetic land area",
}
START = {
    "population_growth_rate": "2016", "economic_growth_rate": "2016", "sector_growth_rate": "2016",
    "annual_average_inflation_rate": "2016", "monthly_inflation_rate": "2015-02",
    "annual_inflation_rate": "2016-01",
}
ALIASES = MappingProxyType({f: t for t, fields in JOIN.items() for f in fields.split()})


def _registry():
    for table, columns in TYPES.items():
        frequency = "static" if table == "geography" else "monthly" if table == "inflation" else "annual"
        for field, kind in columns.items():
            if (kind not in (int, float) or field == "simulation_seed" or field in KEYS[table]
                    or table == "socioeconomic_indicators" and field in ALIASES):
                continue
            units = unit(field)
            if units is None:
                raise ValueError(f"Missing unit for {field}")
            basis = next((prefix for prefix in ("synthetic 2018 PHP", "nominal PHP") if units.startswith(prefix)), None)
            if units == "index (2018=100)" or field in ("annual_inflation_rate", "monthly_inflation_rate",
                                                        "annual_average_inflation_rate"):
                basis = "2018 annual mean = 100"
            if field == "gdp_deflator":
                basis = "2018 annual value = 100"
            if field in ("economic_growth_rate", "sector_growth_rate"):
                basis = "synthetic 2018 PHP"
            if field in ("sector_share", "savings_rate"):
                basis = "nominal PHP"
            first, last = {"static": (None, None), "monthly": ("2015-01", "2025-12"),
                           "annual": ("2015", "2025")}[frequency]
            yield field, Indicator(field, LABELS.get(field, field.replace("_", " ").capitalize()),
                                   table, field, units, DENOMINATORS.get(field), frequency, KEYS[table],
                                   basis, START.get(field, first), last)


INDICATORS = MappingProxyType(dict(_registry()))
