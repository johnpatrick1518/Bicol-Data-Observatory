"""Shared Gate H3 filters, chart panels and accessible value tables."""

import calendar
import logging

import plotly.graph_objects as go
import streamlit as st
from duckdb import Error as DuckDBError

from ...analytics.catalog import INDICATORS
from ...schema import MONTHS, NAMES, PROVINCES, REGION, SECTORS, YEARS
from ..services import socioeconomic as service
from . import data_table, error_notice, format_value, loading, page_heading, provenance, result_state
from .charts import _style, chart_theme, comparison_figure

LABEL = {
    "real_gdp": "Real GDP", "nominal_gdp": "Nominal GDP",
    "annual_per_capita_poverty_threshold": "Poverty threshold (annual per person)",
    "poverty_incidence_families": "Family poverty incidence",
    "poverty_incidence_population": "Population poverty incidence",
    "consumer_price_index": "Consumer price index (CPI)",
    "labor_force_participation_rate": "Labor force participation rate",
}


def label(field):
    return LABEL.get(field, INDICATORS[field].label)


def one(result):
    return result["records"][0]["value"] if result["records"] else None


def controls(domain):
    with st.container(border=True):
        first, second = st.columns(2)
        area = first.selectbox("Geographic scope", (REGION, *PROVINCES),
                               format_func=lambda x: NAMES[x] + (" · derived region" if x == REGION else ""),
                               key=f"{domain}_area")
        year = second.selectbox("Reference year", tuple(reversed(YEARS)), key=f"{domain}_year")
        month = sector = None
        if domain == "economy":
            third, fourth = st.columns(2)
            month = third.selectbox("Price snapshot month", tuple(MONTHS), index=11,
                                    format_func=lambda x: calendar.month_name[x], key=f"{domain}_month")
            sector = fourth.selectbox("Sector trend", SECTORS, key=f"{domain}_sector")
            st.caption("Monthly trends use the selected year. Sector selection changes the output trend, not the three-sector composition.")
    return area, year, month, sector


def begin(domain, title, description):
    page_heading(title, description, "BSDA / SOCIOECONOMIC INDICATORS")
    area, year, month, sector = controls(domain)
    try:
        with loading():
            data = service.domain_results(domain, area, year, month, sector)
    except (OSError, ValueError, DuckDBError):
        logging.getLogger(__name__).exception("Socioeconomic page data unavailable")
        error_notice()
        return None
    st.subheader(f"{NAMES[area]} · {year}", anchor=False)
    return area, year, month, sector, data


def metrics(results, period, columns=3):
    pairs = tuple(results.items())
    for i in range(0, len(pairs), columns):
        for col, (field, result) in zip(st.columns(columns), pairs[i:i + columns]):
            with col, st.container(border=True):
                unit = result["unit"] or INDICATORS[field].unit
                st.metric(label(field), format_value(one(result), unit, compact=True))
                st.caption(f"{period} · {unit}" + (" · B = billion" if field in ("real_gdp", "nominal_gdp") else ""))
                result_state(result)


def chart(fig, key):
    st.plotly_chart(fig, key=key, theme=None, width="stretch", config={"displaylogo": False})


def line_figure(title, results, reference=None, *, theme=None):
    """Combine series only when units and price bases match."""
    refs = {(r["unit"], r["price_basis"]) for r in results.values()}
    if len(refs) != 1:
        raise ValueError("Chart axes cannot combine different units or price bases")
    frequencies = {INDICATORS[f].frequency for f in results}
    if len(frequencies) != 1:
        raise ValueError("Chart axes cannot combine different temporal grains")
    unit, _ = next(iter(refs))
    colors = chart_theme(theme)
    fig = go.Figure()
    for i, (field, result) in enumerate(results.items()):
        records = result["records"]
        fig.add_trace(go.Scatter(x=[r["period"] for r in records], y=[r["value"] for r in records],
                                 name=label(field), mode="lines+markers", connectgaps=False,
                                 line=dict(color=colors["accent"] if i == 0 else colors["muted"],
                                           dash="solid" if i == 0 else "dash", width=2.5), marker=dict(size=5),
                                 hovertemplate=f"%{{x}}<br>%{{y:,.2f}} {unit}"))
    if reference is not None:
        fig.add_shape(type="line", x0=str(reference), x1=str(reference), y0=0, y1=1, yref="paper",
                      line=dict(color=colors["muted"], dash="dot", width=1))
    fig.update_xaxes(type="category", nticks=6)
    fig.update_yaxes(title=unit, ticksuffix="%" if unit == "percent" else "")
    _style(fig, colors, title)
    fig.update_layout(showlegend=len(results) > 1, legend=dict(orientation="h", y=-0.26, font=dict(size=10)))
    return fig


def trend(title, results, key, reference=None):
    st.subheader(title, anchor=False)
    states = [result_state(r) for r in results.values()]
    if any(states):
        chart(line_figure("Synthetic observations", results, reference), key)
    with st.expander("View data table"):
        data_table(f"Synthetic {title.lower()}", ("Indicator", "Period", "Value", "Unit", "Price or index basis"),
                   [(label(field), r["period"], format_value(r["value"], result["unit"]),
                     result["unit"], result["price_basis"] or "—")
                    for field, result in results.items() for r in result["records"]])


def compare(field, result, area, year, key):
    st.subheader(f"Provincial {label(field).lower()} comparison", anchor=False)
    st.caption(f"{year} · {result['unit']} · Region V is not a provincial observation.")
    if result_state(result):
        chart(comparison_figure(result, field, area, year), key)
    with st.expander("View comparison table"):
        data_table(f"Synthetic provincial comparison · {year}", ("Province", result["unit"], "Rank"),
                   [(NAMES[r["geo_id"]], format_value(r["value"], result["unit"]),
                     r["rank"] if r["rank"] is not None else "Unavailable") for r in result["records"]])


def bars(title, entries, unit, key):
    """Render categorical values as supplied; missing values stay absent."""
    st.subheader(title, anchor=False)
    if any(value is None for _, value in entries) or not entries:
        st.info("Unavailable values are not plotted or treated as zero.")
    shown = [(name, value) for name, value in entries if value is not None]
    if shown:
        colors = chart_theme()
        fig = go.Figure(go.Bar(x=[v for _, v in shown], y=[n for n, _ in shown], orientation="h",
                               marker_color=colors["accent"]))
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(title=unit, ticksuffix="%" if unit == "percent" else "")
        chart(_style(fig, colors, "Synthetic observations"), key)
    with st.expander("View data table"):
        data_table(f"Synthetic {title.lower()}", ("Measure", unit),
                   [(n, format_value(v, unit)) for n, v in entries])


def finish(data):
    provenance(next(iter(data["kpis"].values())))
