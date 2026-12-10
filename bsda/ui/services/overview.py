"""Public, bounded cache over the existing read-only provider and Gate E APIs."""

import streamlit as st

from ...analytical_provider import AnalyticalProvider
from ...analytics.comparison import provincial_comparison
from ...analytics.profiles import series
from ...schema import NAMES, REGION, YEARS, file_hash
from ...storage import MANIFEST, PUBLISHED
from ..state.filters import KPI_FIELDS


@st.cache_resource(ttl=1800, max_entries=2, show_spinner=False)
def verified_provider(manifest_sha256):
    if file_hash(PUBLISHED / MANIFEST) != manifest_sha256:
        raise ValueError("Published storage identity changed")
    return AnalyticalProvider()


def get_overview(provider, area, year, indicator):
    if area not in NAMES or type(year) is not int or year not in YEARS or indicator not in KPI_FIELDS:
        raise ValueError("Select a compatible area, annual period and indicator")
    scope = "regional" if area == REGION else "provincial"
    selected = {"scope": scope, "geo_ids": (area,)}
    return {
        "kpis": {f: series(provider, f, **selected, periods=(year,)).to_dict() for f in KPI_FIELDS},
        "trend": series(provider, indicator, **selected).to_dict(),
        "comparison": provincial_comparison(provider, indicator, period=year, direction="descending").to_dict(),
    }


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def _cached_overview(manifest_sha256, area, year, indicator):
    return get_overview(verified_provider(manifest_sha256), area, year, indicator)


def overview_results(filters):
    return _cached_overview(file_hash(PUBLISHED / MANIFEST), filters.area, filters.year, filters.indicator)
