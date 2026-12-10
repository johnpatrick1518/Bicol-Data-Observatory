"""Overview filter state: widget state is held per Streamlit session."""

from dataclasses import dataclass

import streamlit as st

from ...analytics.catalog import INDICATORS
from ...schema import NAMES, REGION, YEARS

KPI_FIELDS = ("population", "real_gdp", "poverty_incidence_families", "average_family_income", "employment_rate")


@dataclass(frozen=True)
class OverviewFilter:
    area: str
    year: int
    indicator: str


def controls():
    with st.container(border=True, gap="small"):
        st.caption("REFERENCE FILTERS")
        l, m, r = st.columns((2, 1, 2))
    with l:
        area = st.selectbox("Geographic scope", (REGION, *(g for g in NAMES if g != REGION)),
                            format_func=lambda g: NAMES[g] + (" · derived region" if g == REGION else ""),
                            key="overview_area")
    with m:
        year = st.selectbox("Reference year", tuple(reversed(YEARS)), key="overview_year")
    with r:
        indicator = st.selectbox("Chart indicator", KPI_FIELDS, format_func=lambda f: INDICATORS[f].label,
                                 key="overview_indicator")
    return OverviewFilter(area, year, indicator)
