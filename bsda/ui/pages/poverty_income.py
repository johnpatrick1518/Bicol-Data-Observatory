import streamlit as st

from bsda.ui.components.socioeconomic import bars, begin, finish, label, metrics, one, trend


def render():
    page = begin("poverty_income", "Poverty & Income", "Separate family and population poverty measures, with nominal and real family income.")
    if page is None:
        return
    area, year, _, _, data = page
    metrics(data["kpis"], year)
    st.caption("At regional scope, poverty and food thresholds are population-weighted synthetic proxies."
               if area == "BICOL" else "Thresholds are synthetic nominal PHP per person per year.")
    left, right = st.columns(2)
    with left:
        trend("Poverty incidence history", {f: data["trends"][f] for f in (
              "poverty_incidence_families", "poverty_incidence_population")}, "pov-incidence", year)
    with right:
        budget = data["budget"]
        bars(f"Family budget · {year}", [(label(f), one(r)) for f, r in budget.items()],
             budget["average_family_income"]["unit"], "pov-budget")
    left, right = st.columns(2)
    with left:
        trend("Nominal family income history", {"average_family_income": data["trends"]["average_family_income"]},
              "pov-nominal", year)
    with right:
        trend("Real family income history", {"real_family_income": data["trends"]["real_family_income"]},
              "pov-real", year)
    finish(data)


render()
