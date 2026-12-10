"""Compatible widgets and accessible provincial charts and tables."""

import plotly.graph_objects as go
import streamlit as st

from ...analytics.catalog import INDICATORS
from ...analytics.contracts import catalog_periods
from ...schema import NAMES, SECTORS
from . import data_table, format_value
from .charts import _style, chart_theme
from .socioeconomic import label


def filters(prefix):
    with st.container(border=True):
        left, right = st.columns(2)
        field = left.selectbox("Indicator", ("population", *(f for f in INDICATORS if f != "population")),
                               format_func=label, key=f"{prefix}_indicator")
        spec = INDICATORS[field]
        period = None
        if spec.frequency != "static":
            period = right.selectbox("Reference period", catalog_periods(spec.frequency)[::-1],
                                     key=f"{prefix}_period_{spec.frequency}")
        sector = (st.selectbox("Sector", SECTORS, key=f"{prefix}_sector") if "sector" in spec.grain else None)
        st.caption(" · ".join(x for x in (spec.frequency.capitalize(), spec.unit, spec.price_basis) if x))
    return field, period, sector


def observation_table(caption, result, geos, periods, *, ranked=False):
    rows = result["records"]
    index = {(r["geo_id"], r["period"]): r for r in rows}
    keys = list(index) if ranked else []
    keys += [(g, p) for p in periods for g in geos if not ranked or (g, p) not in index]
    unit = result["unit"]
    data_table(caption, ("Area", "Period", unit, *(("Rank",) if ranked else ())),
               [(NAMES[g], p or "Static", format_value(index.get((g, p), {}).get("value"), unit),
                 *((index.get((g, p), {}).get("rank") or "Unranked",) if ranked else ())) for g, p in keys])


def history_figure(result, field, geos):
    colors = chart_theme()
    palette = [colors["accent"], "#E28743", "#869DF5", "#D65C98", "#68A658", colors["ink"]]
    periods = catalog_periods(INDICATORS[field].frequency)
    index = {(r["geo_id"], r["period"]): r["value"] for r in result["records"]}
    fig = go.Figure()
    for i, geo in enumerate(geos):
        fig.add_scatter(x=periods, y=[index.get((geo, p)) for p in periods], mode="lines+markers",
                        name=NAMES[geo], connectgaps=False, line={"color": palette[i], "width": 2},
                        marker={"size": 5, "symbol": ("circle", "square", "diamond", "cross", "triangle-up", "x")[i]})
    fig.update_xaxes(type="category", nticks=6)
    fig.update_yaxes(title=result["unit"])
    _style(fig, colors, "Synthetic history")
    fig.update_layout(showlegend=len(geos) > 1, legend=dict(orientation="h", y=-0.23, font=dict(size=10)),
                      height=365, margin=dict(b=70))
    return fig
