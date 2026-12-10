import streamlit as st
from duckdb import Error as DuckDBError

from bsda.scenarios.engine import ANCHOR_YEAR, BOUNDS, PRESETS, UNITS
from bsda.schema import NAMES, REGION
from bsda.ui.components import data_table, page_heading, provenance, result_state
from bsda.ui.components.charts import chart_theme
from bsda.ui.components.lab import figure, number, plot
from bsda.ui.services.lab import scenario_results
from bsda.ui.services.provinces import provider_key

LABELS = {
    "real_gdp": "Real GDP", "nominal_family_income": "Nominal family income", "annual_cpi": "Annual CPI",
    "real_family_income": "Real family income", "purchasing_power_2025_php": "Purchasing power",
}
RATE_KEYS = ("real_gdp_growth_percent", "inflation_percent", "nominal_income_growth_percent")
RATE_LABELS = ("Real GDP growth (%)", "Inflation (%)", "Nominal family income growth (%)")
FIELDS = ("scenario_area", "scenario_preset", "scenario_duration", *RATE_KEYS)


def reset():
    for key in (*FIELDS, "scenario_applied", "scenario_measure"):
        st.session_state.pop(key, None)


def render():
    page_heading("Scenario Simulator", "Hypothetical synthetic what-if, not a forecast. No poverty or employment response is inferred.",
                 "BSDA / ADVANCED ANALYTICS")
    left, right = st.columns(2)
    geo = left.selectbox("Area", tuple(NAMES), index=tuple(NAMES).index(REGION),
                         format_func=NAMES.get, key="scenario_area")
    preset = right.selectbox("Assumptions", (*PRESETS, "custom"), key="scenario_preset",
                             format_func=lambda x: x.replace("_", " ").capitalize())
    with st.form("scenario_inputs"):
        duration = st.number_input("Duration (years)", 1, 10, 5, step=1, key="scenario_duration")
        columns = st.columns(3)
        if preset == "custom":
            rates = tuple(col.number_input(label, float(lo), float(hi), float(default), step=0.1, key=key)
                          for col, label, (lo, hi), default, key in zip(
                              columns, RATE_LABELS, BOUNDS, PRESETS["baseline_reference"], RATE_KEYS, strict=True))
        else:
            rates = None
            for col, label, rate in zip(columns, RATE_LABELS, PRESETS[preset], strict=True):
                col.metric(label, f"{rate:g}%")
        apply = st.form_submit_button("Apply scenario")
    st.button("Reset", on_click=reset, key="scenario_reset")
    if apply:
        try:
            with st.spinner("Applying scenario to the verified historical anchor…", show_time=True):
                results = scenario_results(provider_key(), geo, preset, duration, rates)
        except (OSError, ValueError, DuckDBError):
            st.error("Unavailable: the scenario could not be applied to the verified historical anchor.")
        else:
            st.session_state.scenario_applied = (geo, preset, duration, results)
    if "scenario_applied" not in st.session_state:
        st.info(f"Apply assumptions to load the stored {ANCHOR_YEAR} historical anchor and compare hypothetical paths.")
        return
    area, applied_preset, applied_duration, (chosen, baseline) = st.session_state.scenario_applied
    st.subheader(f"Applied · {NAMES[area]} · {applied_preset.replace('_', ' ').capitalize()} · {applied_duration} years",
                 anchor=False)
    st.caption("Draft inputs do not change these results until Apply. Reset clears both the draft and results.")
    d = chosen["details"]
    unit = d["units"]
    data_table("Applied annual assumptions", ("Rate", "Baseline reference", "Selected scenario"),
               [(label, f"{baseline['details']['assumptions'][k]:g}%", f"{d['assumptions'][k]:g}%")
                for label, k in zip(RATE_LABELS, RATE_KEYS, strict=True)])
    usable = result_state(chosen)
    if baseline is not chosen and baseline["status"] != "ok":
        result_state(baseline)
    if usable:
        field = st.selectbox("Projection measure", tuple(LABELS), format_func=LABELS.get, key="scenario_measure")
        fig = figure()
        anchor = chosen["records"][0]
        fig.add_scatter(x=[anchor["year"]], y=[anchor[field]], name="Historical synthetic anchor",
                        mode="markers", marker=dict(size=10, color=chart_theme()["ink"]))
        for result, name, color, dash in (
            (baseline, "Hypothetical baseline reference", chart_theme()["muted"], "dash"),
            (chosen, "Hypothetical selected scenario", chart_theme()["accent"], "solid"),
        ):
            fig.add_scatter(x=[r["year"] for r in result["records"]], y=[r[field] for r in result["records"]],
                            name=name, mode="lines+markers", line=dict(color=color, dash=dash))
        plot(fig, LABELS[field], "scenario-path", y=unit[field], legend=True)
        st.caption(f"{ANCHOR_YEAR} is stored historical synthetic data. Later years use constant hypothetical annual rates.")
        data_table(f"{LABELS[field]} · {unit[field]}", ("Year", "Type", "Baseline reference", "Selected scenario"),
                   [(r["year"], "Historical anchor" if r["year"] == ANCHOR_YEAR else "Hypothetical",
                     number(next((b[field] for b in baseline["records"] if b["year"] == r["year"]), None), 2),
                     number(r[field], 2)) for r in chosen["records"]])
        with st.expander("All five measures"):
            for name, result in (("Baseline reference", baseline), ("Selected scenario", chosen)):
                data_table(name, ("Year", *(f"{LABELS[f]} · {unit[f]}" for f in LABELS)),
                           [(r["year"], *(number(r[f], 2) for f in LABELS)) for r in result["records"]])
    with st.expander("Scenario assumptions and identity"):
        st.caption("Selected scenario ID")
        st.code(d["scenario_id"], language=None, wrap_lines=True)
        st.caption("Baseline reference ID")
        st.code(baseline["details"]["scenario_id"], language=None, wrap_lines=True)
        st.write(f"Engine {d['engine_version']} · {d['real_income_method']}")
    provenance(chosen)


render()
