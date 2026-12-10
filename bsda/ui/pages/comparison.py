import logging

import streamlit as st
from duckdb import Error as DuckDBError

from bsda.analytics.catalog import INDICATORS
from bsda.analytics.contracts import catalog_periods
from bsda.schema import PROVINCES, REGION
from bsda.ui.components import error_notice, format_value, page_heading, provenance, result_state
from bsda.ui.components.charts import comparison_figure
from bsda.ui.components.provinces import filters, history_figure, observation_table
from bsda.ui.components.socioeconomic import chart, label, one
from bsda.ui.services.provinces import comparison_results, provider_key


def render():
    page_heading("Province Comparison", "Rank provinces and compare their synthetic histories against a separately stored regional benchmark.",
                 "BSDA / PROVINCIAL ANALYSIS")
    field, period, sector = filters("comparison")
    left, right = st.columns(2)
    provinces = left.multiselect("Provinces (choose 2–6)", tuple(PROVINCES), default=list(PROVINCES)[:3],
                                 format_func=PROVINCES.get, key="comparison_provinces")
    direction = right.radio("Rank order", ("descending", "ascending"), format_func=str.capitalize,
                            horizontal=True, key="comparison_direction")
    if len(provinces) < 2:
        st.info("Select at least two provinces to compare.")
        return
    provinces = tuple(sorted(provinces))
    try:
        ranked, regional, history = comparison_results(provider_key(), field, period, sector, provinces, direction)
    except (OSError, ValueError, DuckDBError):
        logging.getLogger(__name__).exception("Comparison results unavailable")
        error_notice()
        return
    st.subheader(f"{label(field)} · {period or 'Static'}", anchor=False)
    st.caption("Ranks use unrounded values. Equal values share a rank; unavailable values are not ranked.")
    with st.container(border=True):
        st.metric("Bicol Region · stored benchmark", format_value(one(regional), regional["unit"], compact=True))
        st.caption(f"{regional['unit']} · {period or 'Static'} · not included in the ranking")
        result_state(regional)
    if result_state(ranked):
        chart(comparison_figure(ranked, field, None, period or "Static"), "h4-ranked")
    observation_table("Synthetic provincial ranking", ranked, provinces, (period,), ranked=True)
    if period is not None:
        st.subheader("Provincial histories", anchor=False)
        if result_state(history):
            chart(history_figure(history, field, provinces), "h4-compare-history")
        with st.expander("View historical data table"):
            observation_table("Synthetic provincial history", history, provinces,
                              catalog_periods(INDICATORS[field].frequency))
    provenance(ranked)


render()
