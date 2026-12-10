"""Visual adapters for Gate E series and comparison results."""

import plotly.graph_objects as go
import streamlit as st

from ...analytics.catalog import INDICATORS
from ...schema import NAMES, PROVINCES


def chart_theme(theme=None):
    dark = (theme or st.context.theme.type or "dark") != "light"
    return {
        "template": "plotly_dark" if dark else "plotly_white", "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)", "accent": "#5EEAD4" if dark else "#0F766E",
        "ink": "#F5F5F5" if dark else "#141417", "muted": "#A1A1AA" if dark else "#595961",
        "grid": "#29292E" if dark else "#DDDDDD", "surface": "#141417" if dark else "#FFFFFF",
    }


def _style(fig, theme, title):
    fig.update_layout(template=theme["template"], title=dict(text=title, font=dict(size=14), x=0.025),
                      paper_bgcolor=theme["paper_bgcolor"], plot_bgcolor=theme["plot_bgcolor"],
                      font=dict(color=theme["ink"], family="system-ui, sans-serif", size=12),
                      hoverlabel=dict(bgcolor=theme["surface"], bordercolor=theme["muted"],
                                      font=dict(color=theme["ink"], family="system-ui, sans-serif", size=12)),
                      margin=dict(l=12, r=14, b=24, t=43), height=310, showlegend=False)
    fig.update_xaxes(gridcolor=theme["grid"], zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=theme["grid"], zeroline=False, automargin=True)
    return fig


def trend_figure(result, indicator, area, year, theme=None):
    colors = chart_theme(theme)
    spec = INDICATORS[indicator]
    rows = result["records"]
    fig = go.Figure(go.Scatter(x=[int(r["period"]) for r in rows], y=[r["value"] for r in rows],
                               mode="lines+markers", line=dict(color=colors["accent"], width=2.6),
                               marker=dict(size=5), connectgaps=False,
                                hovertemplate=f"%{{x}}<br>%{{y:,.2f}} {spec.unit}<extra></extra>"))
    fig.add_vline(x=year, line=dict(color=colors["muted"], dash="dot", width=1))
    fig.update_xaxes(dtick=2, tickformat="d")
    fig.update_yaxes(title=result["unit"], ticksuffix="%" if result["unit"] == "percent" else "")
    return _style(fig, colors, f"Synthetic {spec.label.lower()} · {NAMES[area]}")


def comparison_figure(result, indicator, area, year, theme=None):
    colors = chart_theme(theme)
    rows = [r for r in result["records"] if r["value"] is not None]
    fig = go.Figure(go.Bar(x=[r["value"] for r in rows], y=[PROVINCES[r["geo_id"]] for r in rows],
                           orientation="h", marker_color=[colors["accent"] if r["geo_id"] == area
                                                          else colors["muted"] for r in rows],
                            hovertemplate=f"%{{y}}<br>%{{x:,.2f}} {result['unit']}<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title=result["unit"], ticksuffix="%" if result["unit"] == "percent" else "")
    return _style(fig, colors, f"Synthetic provincial values · {year}")
