import streamlit as st
from duckdb import Error as DuckDBError

from bsda.analytics.catalog import INDICATORS
from bsda.analytics.contracts import catalog_periods
from bsda.analytics.statistics import DISCLAIMER
from bsda.schema import NAMES, SECTORS
from bsda.ui.components import data_table, error_notice, page_heading, provenance, result_state
from bsda.ui.components.charts import chart_theme
from bsda.ui.components.lab import figure, number, plot
from bsda.ui.components.socioeconomic import label
from bsda.ui.services.lab import statistical
from bsda.ui.services.provinces import provider_key


def distribution(desc, observed, field):
    unit = desc["unit"]
    st.subheader("Descriptive statistics", anchor=False)
    if result_state(desc):
        values = [r["value"] for r in observed["records"] if r["value"] is not None]
        left, right = st.columns(2)
        with left:
            fig = figure().add_histogram(x=values, marker_color=chart_theme()["accent"])
            plot(fig, "Synthetic distribution", "statistics-hist", x=unit, y="Count")
        with right:
            fig = figure().add_box(x=values, boxpoints="all", quartilemethod="linear",
                                   marker_color=chart_theme()["accent"], name=label(field))
            plot(fig, "Synthetic box plot", "statistics-box", x=unit)
    counts = desc["details"]
    st.caption(f"{counts['valid_count']} valid values · {counts['null_count']} nulls among {counts['observed_rows']} returned rows.")
    data_table("Descriptive statistics", ("Measure", unit),
               [(r["statistic"].replace("_", " ").title(), number(r["value"])) for r in desc["records"]])
    with st.expander("View observations"):
        data_table("Synthetic observations", ("Area", "Period", unit),
                   [(NAMES[r["geo_id"]], r["period"] or "Static", number(r["value"]))
                    for r in observed["records"]])


def relationship(pearson, spearman, fit, field, second):
    st.subheader("Correlation and regression", anchor=False)
    result_state(fit)
    d = fit["details"]
    st.caption(f"{d['n_pairs']} complete pairs · {d['excluded_keys']} unmatched or null keys excluded.")
    metrics = (("Pearson r", pearson["details"].get("coefficient"), "Dimensionless"),
               ("Spearman ρ", spearman["details"].get("coefficient"), "Dimensionless"),
               ("Slope", d.get("slope"), d.get("slope_units") or "Y unit / X unit"),
               ("Intercept", d.get("intercept"), d["y_unit"]),
               ("In-sample R²", d.get("r_squared"), "Dimensionless"))
    data_table("Exploratory relationship measures", ("Measure", "Value", "Unit"),
               [(name, number(v, 6), unit) for name, v, unit in metrics])
    rows = fit["records"]
    if rows:
        x = f"{label(field)} · {d['x_unit']}"
        y = f"{label(second)} · {d['y_unit']}"
        tags = [f"{NAMES[r['geo_id']]} · {r['period'] or 'Static'}" for r in rows]
        fig = figure().add_scatter(x=[r["x"] for r in rows], y=[r["y"] for r in rows], text=tags,
                                   name="Complete pairs", mode="markers", marker_color=chart_theme()["accent"])
        if "slope" in d:
            ordered = sorted(rows, key=lambda r: r["x"])
            fig.add_scatter(x=[r["x"] for r in ordered], y=[r["fitted"] for r in ordered], name="OLS fit",
                            mode="lines", line=dict(color=chart_theme()["muted"], dash="dash"))
        plot(fig, "Synthetic paired observations", "statistics-scatter", x=x, y=y, legend=True)
    data_table("Complete pairs, fitted values and residuals",
               ("Area", "Period", f"X · {d['x_unit']}", f"Y · {d['y_unit']}", "Fitted Y", "Residual Y"),
               [(NAMES[r["geo_id"]], r["period"] or "Static", *(number(r.get(k)) for k in
                 ("x", "y", "fitted", "residual"))) for r in rows])


def render():
    page_heading("Statistical Explorer", DISCLAIMER, "BSDA / ADVANCED ANALYTICS")
    view = st.radio("Analysis", ("Descriptive statistics", "Correlation and regression"), horizontal=True)
    cross = st.radio("Sample", ("One-area time series", "Provincial cross-section"), horizontal=True,
                     index=1, key="statistics_sample") == "Provincial cross-section"
    left, right = st.columns(2)
    fields = [f for f, spec in INDICATORS.items() if cross or spec.frequency != "static"]
    field = left.selectbox("Indicator (X)", fields, index=fields.index("real_family_income"),
                           format_func=label, key="statistics_field")
    spec = INDICATORS[field]
    second = None
    if view != "Descriptive statistics":
        options = [f for f in fields if INDICATORS[f].frequency == spec.frequency]
        second = right.selectbox("Indicator (Y)", options,
                                 index=options.index("poverty_incidence_families") if
                                 "poverty_incidence_families" in options else 0,
                                 format_func=label, key=f"statistics_y_{spec.frequency}")
    st.caption(f"X: {spec.unit}" + (f" · {spec.price_basis}" if spec.price_basis else ""))
    if second:
        y = INDICATORS[second]
        st.caption(f"Y: {y.unit}" + (f" · {y.price_basis}" if y.price_basis else ""))
    left, right = st.columns(2)
    sector = left.selectbox("X sector", SECTORS) if "sector" in spec.grain else None
    second_sector = right.selectbox("Y sector", SECTORS) if second and "sector" in INDICATORS[second].grain else None
    all_periods = catalog_periods(spec.frequency)
    period = periods = geo = None
    if cross:
        if spec.frequency != "static":
            period = st.selectbox("Reference period", all_periods[::-1], key=f"statistics_period_{spec.frequency}")
        st.caption("Six provinces; the Bicol regional aggregate is excluded.")
    else:
        geo = st.selectbox("Area", tuple(NAMES), format_func=NAMES.get, key="statistics_area")
        left, right = st.columns(2)
        start = left.selectbox("Start period", all_periods, key=f"statistics_start_{spec.frequency}")
        end = right.selectbox("End period", tuple(p for p in all_periods if p >= start)[::-1],
                              key=f"statistics_end_{spec.frequency}")
        periods = tuple(p for p in all_periods if start <= p <= end)
    try:
        results = statistical(provider_key(), field, second, geo, periods, period, sector, second_sector)
    except (OSError, ValueError, DuckDBError):
        error_notice()
        return
    if second:
        relationship(*results, field, second)
    else:
        distribution(*results, field)
    with st.expander("Methodology"):
        st.write("Quartiles use linear interpolation; sample standard deviation requires two observations. "
                 "Relationships match exact area and period keys at the same frequency, use complete pairs only, "
                 "and require at least three pairs and two nonconstant series. Spearman uses average ranks for ties. "
                 "OLS fits one predictor with an intercept; residuals are observed minus fitted. "
                 "No causal, inferential, or out-of-sample claims are made.")
    provenance(results[0])


render()
