"""Offline Plotly maps on Cartesian longitude/latitude axes (no basemap)."""

from html import escape
import math
from pathlib import Path

import plotly.graph_objects as go
from plotly.colors import sample_colorscale
from plotly.offline import get_plotlyjs

from ..analytics.catalog import INDICATORS
from ..schema import PROVINCES

MISSING = "#7d8590"
THEMES = {"light": ("#F8FAFC", "#0F172A"), "dark": ("#09090B", "#F4F4F5")}
SEQUENTIAL = [[0, "#c7e9b4"], [0.5, "#2c7fb8"], [1, "#17236b"]]
DIVERGING = [[0, "#9c2c2c"], [0.5, "#fafafa"], [1, "#164b95"]]


def color_domain(result):
    values = [r["value"] for r in result.records if r["value"] is not None]
    signed = ("growth" in result.indicator or "inflation_rate" in result.indicator
              or any(v < 0 for v in values))
    if signed:
        end = max((abs(v) for v in values), default=0) or 1
        return (-end, end), DIVERGING
    lo, hi = (min(values), max(values)) if values else (0, 1)
    return ((min(0, lo), hi or 1) if lo == hi else (lo, hi)), SEQUENTIAL


def value_color(value, domain, scale):
    return MISSING if value is None else sample_colorscale(scale, [(value-domain[0])/(domain[1]-domain[0])])[0]


def symbol_diameter(value, maximum, diameter=42):
    if value is None:
        return 0
    if value < 0 or maximum < value:
        raise ValueError("Symbol area requires a nonnegative value within the scale")
    return diameter * math.sqrt(value / maximum) if maximum else 0


def _path(feature):
    g = feature["geometry"]
    polygons = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    return " ".join("M " + " L ".join(f"{p[0]},{p[1]}" for p in ring[:-1]) + " Z"
                    for polygon in polygons for ring in polygon)


def _frame(result, period):
    rows = [r for r in result.records if r["period"] == period]
    if not rows:
        raise ValueError("Period not requested")
    return rows


def _title(result, period):
    return f"Synthetic {INDICATORS[result.indicator].label} — {period or 'static'}" + (
        f" ({result.requested['sector']})" if result.requested["sector"] else "")


def _figure(result, collection, period, theme, *, symbols=False):
    bg, fg = THEMES[theme]
    figure = go.Figure()
    rows = _frame(result, period)
    indexed = {r["geo_id"]: r for r in rows}
    features = collection["features"]
    keys = [f["id"] for f in features]
    if len(set(keys)) != len(keys) or set(keys) - set(PROVINCES):
        raise ValueError("Invalid or duplicate provincial map feature")
    domain, scale = color_domain(result)
    colors = {r["geo_id"]: value_color(r["value"], domain, scale) for r in rows}
    figure.update_layout(shapes=[dict(type="path", name=f["id"], path=_path(f), fillrule="evenodd",
                                      fillcolor=("#344967" if theme == "dark" else "#d9e4f1") if symbols
                                      else colors[f["id"]],
                                      line=dict(color=fg, width=0.55), layer="below")
                                 for f in features if indexed[f["id"]]["point"] is not None])
    figure.update_layout(
        template="plotly_dark" if theme == "dark" else "plotly_white", paper_bgcolor=bg, plot_bgcolor=bg,
        title=_title(result, period), margin=dict(l=15, r=15, t=58, b=80), height=650, showlegend=False,
        xaxis=dict(visible=False, range=[122.1,124.65]), yaxis=dict(visible=False, range=[11.55,14.65],
                    scaleanchor="x", scaleratio=1),
        meta={"data_provenance": result.data_provenance, "boundary_provenance": result.boundary_provenance,
              "unit": result.unit, "color_domain": list(domain), "period": period},
        annotations=[dict(x=0, y=-0.035, xref="paper", yref="paper", text=result.boundary_provenance["attribution"],
                          xanchor="left", showarrow=False),
                     dict(x=0, y=-0.075, xref="paper", yref="paper", text=result.boundary_provenance["vintage_notice"],
                          xanchor="left", showarrow=False)])
    plottable = [r for r in rows if r["point"] is not None and r["geo_id"] in keys]
    x = [r["point"][0] for r in plottable]
    y = [r["point"][1] for r in plottable]
    labels = [_hover(r, result.unit) for r in plottable]
    if symbols:
        values = [r["value"] for r in result.records if r["value"] is not None]
        if any(v < 0 for v in values) or scale is DIVERGING:
            raise ValueError("Signed and growth/inflation indicators are unsuitable for proportional symbols")
        maximum = max(values, default=0)
        figure.add_trace(go.Scatter(x=x, y=y, mode="markers", text=labels, hovertemplate="%{text}<extra></extra>",
                                    marker=dict(size=[symbol_diameter(r["value"], maximum) for r in plottable],
                                                sizemode="diameter", color="#21aa7a", line=dict(width=0))))
        overlay = [r for r in plottable if r["value"] is None or r["value"] == 0]
        figure.add_trace(go.Scatter(x=[r["point"][0] for r in overlay], y=[r["point"][1] for r in overlay],
                                    mode="markers", text=[_hover(r, result.unit) for r in overlay],
                                    hovertemplate="%{text}<extra></extra>",
                                    marker=dict(color=fg, size=8,
                                                symbol=["x" if r["value"] is None else "circle-open" for r in overlay])))
        figure.add_annotation(x=1, y=0, xref="paper", yref="paper", showarrow=False,
                              text=f"Largest symbol: {maximum:,.4g} {result.unit}; × unavailable; ○ zero")
    else:
        figure.add_trace(go.Scatter(x=x, y=y, mode="markers", text=labels, hovertemplate="%{text}<extra></extra>",
                                    marker=dict(color=fg, size=5, opacity=0.65)))
        figure.add_trace(go.Scatter(x=[None, None], y=[None, None], mode="markers", hoverinfo="skip",
                                    marker=dict(color=list(domain), cmin=domain[0], cmax=domain[1],
                                                colorscale=scale, showscale=True, colorbar=dict(title=result.unit))))
        figure.add_annotation(x=1, y=0, xref="paper", yref="paper", showarrow=False,
                              text="Gray fill: unavailable")
    return figure


def _hover(row, unit):
    value = "Unavailable" if row["value"] is None else f"{row['value']:,.5g} {unit}"
    return f"{escape(row['name'])} · {row['period'] or 'static'}<br>Synthetic: {value}"


def choropleth(result, collection, period, theme="light"):
    return _figure(result, collection, period, theme)


def proportional_symbols(result, collection, period, theme="light"):
    return _figure(result, collection, period, theme, symbols=True)


def annual_map(result, collection, theme="light"):
    if INDICATORS[result.indicator].frequency != "annual" or not result.requested["periods"]:
        raise ValueError("Temporal maps require annual indicator periods")
    return temporal_map(result, collection, theme)


def temporal_map(result, collection, theme="light", *, initial=None, title_updates=True, steps_periods=None):
    if INDICATORS[result.indicator].frequency == "static" or not result.requested["periods"]:
        raise ValueError("Temporal maps require periods")
    periods = result.requested["periods"] if steps_periods is None else tuple(steps_periods)
    initial = periods[0] if initial is None else initial
    figure = choropleth(result, collection, initial, theme)
    domain, scale = color_domain(result)
    steps = []
    for period in periods:
        rows = {r["geo_id"]: r for r in _frame(result, period)}
        updates = {f"shapes[{i}].fillcolor": value_color(rows[s.name]["value"], domain, scale)
                   for i, s in enumerate(figure.layout.shapes)}
        if title_updates:
            updates["title.text"] = _title(result, period)
        steps.append(dict(label=period, method="update",
                          args=[{"text": [[_hover(rows[s.name], result.unit) for s in figure.layout.shapes]]},
                                updates, [0]]))
    figure.update_layout(sliders=[dict(active=periods.index(initial), steps=steps, currentvalue=dict(prefix="Period: "))])
    return figure


def summary_figure(result, theme="light"):
    bg, fg = THEMES[theme]
    figure = go.Figure(go.Table(header=dict(values=["Province", "Period", f"Synthetic value ({result.unit})"]),
                                cells=dict(values=[[r["name"] for r in result.records],
                                                   [r["period"] or "Static" for r in result.records],
                                                   [r["value"] if r["value"] is not None else "Unavailable"
                                                    for r in result.records]])))
    figure.update_layout(template="plotly_dark" if theme == "dark" else "plotly_white",
                         paper_bgcolor=bg, font_color=fg, title=f"Synthetic provincial summary — {result.indicator}",
                         meta={"data_provenance": result.data_provenance,
                               "boundary_provenance": result.boundary_provenance})
    return figure


def accessible_table(result):
    rows = "".join(f"<tr><th scope='row'>{escape(r['name'])}</th><td>{r['period'] or 'Static'}</td>"
                   f"<td>{r['value'] if r['value'] is not None else 'Unavailable'}</td>"
                   f"<td>{'Available' if r['point'] is not None else 'Unavailable'}</td></tr>" for r in result.records)
    return (f"<table><caption>Synthetic values · {escape(result.unit or 'unavailable')}</caption>"
            "<thead><tr><th scope='col'>Province</th><th scope='col'>Period</th><th scope='col'>Value</th>"
            f"<th scope='col'>Geometry</th></tr></thead><tbody>{rows}</tbody></table>")


def write_demo(path, figure, result):
    """Bundle JavaScript and deny network access in the standalone document."""
    path = Path(path)
    script = get_plotlyjs()
    background = figure.layout.paper_bgcolor
    foreground = "#F4F4F5" if background == THEMES["dark"][0] else "#0F172A"
    figure_html = figure.to_html(full_html=False, include_plotlyjs=False, div_id="bsda-map",
                                 config={"displaylogo": False, "responsive": True},
                                 post_script=("document.body.dataset.rendered = 'yes';"
                                              "document.body.dataset.polygons = "
                                              "document.querySelectorAll('#bsda-map .shapelayer path').length;"))
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                     "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
                     "script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; "
                     "img-src data: blob:; connect-src 'none'\">"
                     "<title>BSDA synthetic geographic demonstration</title>"
                     f"<style>body{{font:16px system-ui;margin:2rem;background:{background};color:{foreground}}}"
                     "table{border-collapse:collapse}"
                     "th,td{padding:.35em .65em;border:1px solid #777;text-align:left}</style>"
                     f"<script>{script}</script></head><body data-rendered='no'>"
                     "<h1>BSDA · Synthetic geographic demonstration</h1>"
                     f"<p>{escape(result.data_provenance['notice'])}</p>"
                     f"<p>{escape(result.boundary_provenance['attribution'])} "
                     f"{escape(result.boundary_provenance['vintage_notice'])}</p>"
                     f"<p>License: {escape(result.boundary_provenance['license_url'])}</p>"
                     f"{accessible_table(result)}{figure_html}</body></html>\n")


def demos(directory):
    from ..analytical_provider import AnalyticalProvider
    from .boundaries import load
    from .joins import join

    provider = AnalyticalProvider()
    collection, geometries, manifest = load()
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    jobs = (
        ("choropleth", "poverty_incidence_families", (2025,), lambda r: choropleth(r, collection, "2025")),
        ("symbols", "population", (2025,), lambda r: proportional_symbols(r, collection, "2025", "dark")),
        ("annual", "economic_growth_rate", (2015, 2019, 2022, 2025), lambda r: annual_map(r, collection)),
        ("summary", "real_family_income", (2025,), summary_figure),
    )
    for name, metric, periods, make in jobs:
        result = join(provider, geometries, manifest, metric, periods=periods)
        path = directory / (name + ".html")
        write_demo(path, make(result), result)
        print(path.name, path.stat().st_size, "bytes", flush=True)


if __name__ == "__main__":
    demos(Path("reports/gate-g/demos"))
