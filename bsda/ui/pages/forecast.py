import streamlit as st
from duckdb import Error as DuckDBError

from bsda.forecasting.evaluation import DISCLOSURE, FREEZE, HORIZONS, FAMILIES, schedule
from bsda.schema import NAMES, REGION
from bsda.ui.components import data_table, page_heading, provenance
from bsda.ui.components.charts import chart_theme
from bsda.ui.components.lab import figure, number, plot
from bsda.ui.services.lab import forecast_diagnostics
from bsda.ui.services.provinces import provider_key

MODELS = dict(zip(FAMILIES, ("Naive", "Seasonal Naive", "Ridge", "Holt"), strict=True))
COLORS = ("#E28743", "#869DF5", "#D65C98", "#68A658")
UNIT = "CPI index points"
VIEWS = ("Evaluation", "Hypothetical projections")


def configuration(row):
    if row is None:
        return "Unavailable"
    params = ", ".join(f"{k}={v:g}" for k, v in sorted(row["parameters"].items()))
    return MODELS[row["model"]] + (f" ({params})" if params else "")


def chronology(observed, lead):
    fig = figure()
    rows = observed["records"]
    fig.add_scatter(x=[r["period"] for r in rows], y=[r["value"] for r in rows],
                    name="Historical synthetic CPI", mode="lines", line_color=chart_theme()["accent"])
    for name, color in (("validation", "#869DF5"), ("holdout", "#E28743")):
        targets = schedule(name, lead)
        fig.add_vrect(x0=targets[0][1], x1=targets[-1][1], fillcolor=color, opacity=0.18, line_width=0)
    plot(fig, "Training history and evaluation targets", "forecast-chronology", y=UNIT)


def scores(caption, rows):
    data_table(caption, ("Configuration", "MAE · index points", "RMSE · index points", "Scored / expected"),
               [(configuration(r), number(r["mae"], 5), number(r["rmse"], 5),
                 f"{r['scored_count']} / {r['expected_count']}") for r in rows])


def evaluation(evidence, observed, points, lead):
    detail = evidence["details"]
    validation = [r for r in detail["validation_scores"] if r["lead"] == lead]
    holdout = [r for r in detail["holdout_scores"] if r["lead"] == lead]
    scores("Holdout · frozen family finalists (not used for selection)", holdout)
    if len(holdout) < len(FAMILIES) or any(r["scored_count"] < r["expected_count"] for r in holdout):
        st.warning("Partial holdout coverage: at least one family or target is unavailable.")
    with st.expander("View all validation candidates"):
        scores("Validation · hyperparameter candidates, not holdout models", validation)
    valid, held = (schedule(split, lead) for split in ("validation", "holdout"))
    st.caption(f"Expanding training prefixes begin in 2015 and end at each origin. Before the first validation target, "
               f"the prefix ends {valid[0][0]}. Validation targets: {valid[0][1]}–{valid[-1][1]} "
               f"({len(valid)} per candidate); freeze: {FREEZE}. Holdout targets: {held[0][1]}–{held[-1][1]} "
               f"({len(held)} per finalist). Shading marks targets, not fitted training periods.")
    chronology(observed, lead)
    split = st.radio("Diagnostics split", ("holdout", "validation"), format_func=str.capitalize, horizontal=True,
                     key="forecast_split")
    selected = [r for r in points if r["split"] == split]
    if not any(r["prediction"] is not None for r in selected):
        st.info("Unavailable: no predictions for this split.")
        return
    actual = {r["target"]: r["actual"] for r in selected}
    fig = figure().add_scatter(x=list(actual), y=list(actual.values()), name="Actual synthetic CPI",
                               mode="lines+markers", line_color=chart_theme()["ink"])
    residuals = figure()
    for model, color in zip(FAMILIES, COLORS, strict=True):
        rows = [r for r in selected if r["model"] == model]
        if not rows:
            continue
        for chart, field in ((fig, "prediction"), (residuals, "residual")):
            chart.add_scatter(x=[r["target"] for r in rows], y=[r[field] for r in rows],
                              name=MODELS[model], mode="lines+markers", connectgaps=False, line_color=color)
    plot(fig, "Actual vs predicted · frozen finalists", "forecast-actual", y=UNIT, legend=True)
    residuals.add_hline(y=0, line_dash="dot", line_color=chart_theme()["muted"])
    plot(residuals, "Residuals · actual minus predicted", "forecast-residual", y=UNIT, legend=True)
    with st.expander("View evaluation observations"):
        data_table("Chronological evaluation rows", ("Model", "Origin", "Target", "Actual", "Predicted", "Residual", "Status"),
                   [(configuration(r), r["origin"], r["target"], number(r["actual"]), number(r["prediction"]),
                     number(r["residual"]), r["reason"] or "Scored") for r in selected])


def projection(evidence, observed):
    frozen = evidence["details"]["selection"]["12"]["winner"]
    st.subheader("CPI projections · January 2026–December 2027", anchor=False)
    st.caption(f"12-month validation winner refitted through December 2025: {configuration(frozen)}. "
               "Leads 13–24 are beyond the evaluated horizon. No prediction intervals.")
    projected = evidence["projection"]
    if not any(r["prediction"] is not None for r in projected):
        st.info("Unavailable: no valid forecast path.")
        return
    if any(r["prediction"] is None for r in projected):
        st.warning("Partial projection coverage.")
    history = observed["records"][-36:]
    fig = figure().add_scatter(x=[r["period"] for r in history], y=[r["value"] for r in history],
                               name="Historical synthetic CPI", mode="lines", line_color=chart_theme()["ink"])
    for beyond, path in ((False, projected[:12]), (True, projected[11:])):
        fig.add_scatter(x=[r["target"] for r in path], y=[r["prediction"] for r in path],
                        name="Beyond evaluated horizon" if beyond else "Hypothetical CPI",
                        mode="lines+markers", connectgaps=False,
                        line=dict(color=chart_theme()["accent"], dash="dot" if beyond else "solid"))
    plot(fig, "Historical synthetic CPI and hypothetical path", "forecast-projection", y=UNIT, legend=True)
    data_table("Hypothetical monthly CPI projections", ("Target", "Lead", UNIT, "Horizon status"),
               [(r["target"], r["lead"], number(r["prediction"]), "Beyond evaluated horizon"
                 if r["beyond_evaluated_horizon"] else "Within evaluated horizon") for r in projected])


def render():
    page_heading("Forecasting Lab", DISCLOSURE, "BSDA / ADVANCED ANALYTICS")
    with st.form("forecast_filters"):
        left, right = st.columns(2)
        geo = left.selectbox("CPI series", tuple(NAMES), index=tuple(NAMES).index(REGION),
                             format_func=NAMES.get, key="forecast_area")
        lead = right.selectbox("Evaluation horizon", HORIZONS, format_func=lambda h: f"{h} month" + ("s" if h > 1 else ""),
                               key="forecast_lead")
        apply = st.form_submit_button("Apply forecast filters")
    if apply:
        try:
            with st.spinner("Preparing verified evaluation diagnostics…", show_time=True):
                result = forecast_diagnostics(provider_key(), geo, lead)
        except (OSError, ValueError, DuckDBError, KeyError, StopIteration):
            st.error("Unavailable: approved CPI evaluation diagnostics could not be verified.")
        else:
            st.session_state.forecast_applied = (geo, lead, result)
    if "forecast_applied" not in st.session_state:
        st.info("Apply a CPI series and horizon to load the approved evaluation and hypothetical projections.")
        return
    geo, lead, (evidence, observed, points) = st.session_state.forecast_applied
    winner = evidence["details"]["selection"][str(lead)]["winner"]
    st.subheader(f"{NAMES[geo]} · {lead}-month evaluation", anchor=False)
    st.caption("Monthly CPI · 2018 annual mean = 100")
    st.success(f"Validation-selected model: {configuration(winner)}")
    st.caption("Selection used validation MAE, then RMSE and the approved tie-breaks. Holdout performance did not select models.")
    if evidence["status"] != "ok":
        st.warning("The approved evaluation has partial or unavailable coverage.")
    view = st.radio("Forecast view", VIEWS, horizontal=True, key="forecast_view")
    if view == VIEWS[0]:
        evaluation(evidence, observed, points, lead)
    else:
        projection(evidence, observed)
    provenance(observed)


render()
