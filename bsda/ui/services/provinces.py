"""Shared H4 selection and read-only analytics adapters."""

import streamlit as st

from ...analytics.catalog import INDICATORS
from ...analytics.comparison import provincial_comparison
from ...analytics.contracts import catalog_periods
from ...analytics.profiles import series
from ...geography.joins import province_summary
from ...schema import PROVINCES, REGION, SECTORS, file_hash
from ...storage import MANIFEST, PUBLISHED
from .overview import verified_provider


def provider_key():
    return file_hash(PUBLISHED / MANIFEST)


def selection(field, period, sector):
    spec = INDICATORS.get(field)
    if spec is None or period not in catalog_periods(spec.frequency):
        raise ValueError("Choose a compatible indicator and period.")
    if sector not in (SECTORS if "sector" in spec.grain else (None,)):
        raise ValueError("Choose a compatible sector.")
    return None if period is None else (period,)


def compare(provider, field, period, sector, provinces, direction):
    periods = selection(field, period, sector)
    if not 2 <= len(provinces) <= 6 or len(set(provinces)) != len(provinces) or set(provinces) - set(PROVINCES):
        raise ValueError("Select two to six distinct provinces.")
    return tuple(result.to_dict() for result in (
        provincial_comparison(provider, field, period=period, sector=sector, geo_ids=provinces, direction=direction),
        series(provider, field, scope="regional", geo_ids=(REGION,), periods=periods, sector=sector),
        series(provider, field, scope="provincial", geo_ids=provinces, sector=sector),
    ))


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def comparison_results(key, field, period, sector, provinces, direction):
    return compare(verified_provider(key), field, period, sector, provinces, direction)


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def geography_results(key, field, period, sector, province, temporal):
    periods = selection(field, period, sector)
    provider = verified_provider(key)
    return (
        series(provider, field, scope="provincial", periods=None if temporal else periods, sector=sector).to_dict(),
        province_summary(provider, province, field, sector=sector).to_dict(),
    )
