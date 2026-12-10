import logging

import streamlit as st
from duckdb import Error as DuckDBError

from bsda.analytics.catalog import INDICATORS
from bsda.analytics.contracts import catalog_periods
from bsda.geography.boundaries import VINTAGE_NOTICE
from bsda.schema import PROVINCES
from bsda.ui.components import error_notice, format_value, page_heading, provenance, result_state
from bsda.ui.components.provinces import filters, history_figure, observation_table
from bsda.ui.components.socioeconomic import chart, label
from bsda.ui.services import geographic
from bsda.ui.services.provinces import geography_results, provider_key


def render():
    page_heading("Geographic Intelligence", "Explore synthetic provincial values offline. Maps load only on request.",
                 "BSDA / SPATIAL ANALYSIS")
    field, period, sector = filters("geography")
    spec = INDICATORS[field]
    all_periods = catalog_periods(spec.frequency)
    modes = ["Choropleth", "Proportional symbols"]
    if period is not None:
        modes.append("Temporal")
    with st.container(border=True, gap="small"):
        st.caption("MAP & PROFILE")
        left, right = st.columns((3, 2))
        mode = left.radio("Map view", modes, horizontal=True, key="geography_mode")
        province = right.selectbox("Province profile", tuple(PROVINCES), format_func=PROVINCES.get,
                                   key="geography_province")
    try:
        key = provider_key()
        summary, profile = geography_results(key, field, period, sector, province, True)
    except (OSError, ValueError, DuckDBError):
        logging.getLogger(__name__).exception("Geographic data unavailable")
        error_notice()
        return
    issues = not geographic.symbol_compatible(field, summary["records"]) and mode == "Proportional symbols"
    st.caption(geographic.geometry_notice())
    if issues:
        st.info("Proportional symbols require nonnegative magnitudes. Choose Choropleth or Temporal for signed values or growth and inflation rates.")
    else:
        show = st.toggle("Load offline map", key="geography_show")
        if show:
            st.subheader(f"Synthetic {label(field).lower()}" + (f" · {sector}" if sector else ""), anchor=False)
            st.caption(f"{period or 'Static'} · {spec.unit}" if mode != "Temporal" else f"Use the map slider to change period · {spec.unit}")
            theme = "light" if st.context.theme.type == "light" else "dark"
            try:
                with st.spinner("Loading verified boundaries and drawing the offline map…", show_time=True):
                    fig, joined = geographic.load_map(key, field, sector, mode, period, theme)
                    chart(fig, "h4-offline-map")
                if mode == "Proportional symbols":
                    maximum = max((r["value"] for r in joined.records if r["value"] is not None), default=0)
                    st.caption(f"**Symbol key** · Area encodes value · Maximum: {format_value(maximum, spec.unit)} {spec.unit} · × unavailable · ○ zero")
                else:
                    st.caption("**Color key** · Gray = unavailable · Scale fixed across comparable periods")
            except (OSError, ValueError, DuckDBError, KeyError):
                logging.getLogger(__name__).exception("Offline map unavailable")
                st.error("Verified boundaries could not be loaded. The tabular values remain available.")
    st.caption(geographic.attribution())
    st.caption(VINTAGE_NOTICE + " · [CC BY 3.0 IGO license](https://creativecommons.org/licenses/by/3.0/igo/)")

    st.subheader("Provincial values", anchor=False)
    snapshot = [r for r in summary["records"] if r["period"] == period]
    count = sum(r["value"] is not None for r in snapshot)
    if count < len(PROVINCES):
        if count:
            st.warning(f"Partial coverage: {count} of {len(PROVINCES)} provinces have a value.")
        else:
            st.info("Unavailable: no observations for this reference period.")
    observation_table("Synthetic values · reference period", summary, PROVINCES, (period,))
    if mode == "Temporal":
        with st.expander("View all comparable periods"):
            result_state(summary)
            observation_table("Synthetic values · all periods", summary, PROVINCES, all_periods)

    st.subheader(f"{PROVINCES[province]} · indicator profile", anchor=False)
    if result_state(profile) and period is not None:
        chart(history_figure(profile, field, (province,)), "h4-profile")
    with st.expander("View provincial profile table"):
        observation_table("Synthetic provincial profile", profile, (province,), all_periods)
    provenance(summary)


render()
