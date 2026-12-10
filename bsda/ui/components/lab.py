"""Shared analytical figure presentation, without computation."""

import plotly.graph_objects as go

from .charts import _style, chart_theme
from .socioeconomic import chart


def figure():
    return go.Figure()


def plot(fig, title, key, *, x=None, y=None, legend=False):
    _style(fig, chart_theme(), title)
    fig.update_xaxes(title=x, nticks=6)
    fig.update_yaxes(title=y)
    if legend:
        fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.25, font=dict(size=10)),
                          height=375, margin=dict(b=80))
    chart(fig, key)


def number(value, digits=4):
    return "Unavailable" if value is None else f"{value:,.{digits}f}"
