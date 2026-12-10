import logging

import streamlit as st

from bsda.analytics.catalog import INDICATORS
from bsda.schema import NAMES
from bsda.ui.components import (data_table, error_notice, format_value, kpi, loading,
                                page_heading, provenance, result_state)
from bsda.ui.components.charts import comparison_figure, trend_figure
from bsda.ui.services.overview import overview_results
from bsda.ui.state.filters import KPI_FIELDS, controls


def render():
    page_heading("Executive Overview", "Bicol Data Observatory · A regional analytical snapshot.",
                 "BSDA / REGIONAL INTELLIGENCE")
    filters = controls()
    try:
        with loading():
            results = overview_results(filters)
    except (OSError, ValueError):
        logging.getLogger(__name__).exception("Overview data unavailable")
        error_notice()
        return
    st.subheader(f"{NAMES[filters.area]} · {filters.year}", anchor=False)
    with st.container(key="bsda-metrics"):
        for chunk in (KPI_FIELDS[:3], KPI_FIELDS[3:]):
            for column, field in zip(st.columns(len(chunk)), chunk):
                with column:
                    kpi(field, results["kpis"][field], filters.year)
                    result_state(results["kpis"][field])

    trend, comparison = (results[k] for k in ("trend", "comparison"))
    spec = INDICATORS[filters.indicator]
    st.caption(" · ".join((spec.label, spec.unit, spec.price_basis or "No monetary price basis")))
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("Historical trend", anchor=False)
        if result_state(trend):
            st.plotly_chart(trend_figure(trend, filters.indicator, filters.area, filters.year),
                            theme=None, width="stretch", config={"displaylogo": False})
        with st.expander("Trend data table"):
            data_table("Synthetic annual series", ("Year", spec.unit),
                       [(r["period"], format_value(r["value"], spec.unit)) for r in trend["records"]])
    with right, st.container(border=True):
        st.subheader("Provincial comparison", anchor=False)
        if result_state(comparison):
            st.plotly_chart(comparison_figure(comparison, filters.indicator, filters.area, filters.year),
                            theme=None, width="stretch", config={"displaylogo": False})
        with st.expander("Comparison data table"):
            data_table(f"Synthetic provinces · {filters.year}", ("Province", spec.unit),
                       [(NAMES[r["geo_id"]], format_value(r["value"], spec.unit)) for r in comparison["records"]])
    provenance(trend)


render()
