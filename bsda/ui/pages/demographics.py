import streamlit as st

from bsda.ui.components.socioeconomic import begin, compare, finish, metrics, trend


def render():
    page = begin("demographics", "Demographics", "Population, households and urbanization in the simulated baseline.")
    if page is None:
        return
    area, year, _, _, data = page
    metrics(data["kpis"], year)
    st.caption("Population growth is relative to the prior year. Density uses synthetic land area.")
    left, right = st.columns(2)
    with left:
        trend("Population history", {"population": data["trends"]["population"]}, "dem-pop", year)
    with right:
        compare("population", data["comparison"]["population"], area, year, "dem-compare")
    left, right = st.columns(2)
    with left:
        trend("Average household size", {"average_household_size": data["trends"]["average_household_size"]},
              "dem-households", year)
    with right:
        trend("Urban population count", {"urban_population": data["trends"]["urban_population"]}, "dem-urban", year)
    finish(data)


render()
