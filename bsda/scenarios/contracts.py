"""Typed assumptions and output rows; user rates are expressed as percentages."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Assumptions:
    real_gdp_growth_percent: float
    inflation_percent: float
    nominal_income_growth_percent: float
    duration: int


@dataclass(frozen=True)
class ScenarioPoint:
    geo_id: str
    year: int
    elapsed_years: int
    kind: str
    parent_run_id: str
    projection_scenario_id: str
    real_gdp: float
    nominal_family_income: float
    annual_cpi: float
    real_family_income: float
    purchasing_power_2025_php: float
