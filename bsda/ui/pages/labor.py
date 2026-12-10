import streamlit as st

from bsda.ui.components import format_value, result_state
from bsda.ui.components.socioeconomic import bars, begin, compare, finish, label, metrics, one, trend


def render():
    page = begin("labor", "Labor Market", "Employment, unemployment, underemployment and participation in the simulated baseline.")
    if page is None:
        return
    area, year, _, _, data = page
    metrics(data["kpis"], year, columns=2)
    st.caption("Employment and unemployment are shares of the labor force. Underemployment is a share of employed people; participation is a share of the working-age population.")
    change = data["change"]
    if result_state(change):
        st.caption(f"Unemployment rate change vs prior year: {format_value(one(change), change['unit'])} percentage points. This is not a relative percent change.")
    left, right = st.columns(2)
    with left:
        trend("Employment and unemployment rate history", data["trends"], "labor-trend", year)
    with right:
        composition = data["composition"]
        bars(f"Labor force composition · {year}", [(label(f), one(composition[f])) for f in (
             "employed_population", "unemployed_population")], "persons", "labor-composition")
        underemployed = composition["underemployed_population"]
        st.caption("Underemployed (included in employed, not an additional component): "
                   f"{format_value(one(underemployed), underemployed['unit'])} persons.")
    left, right = st.columns(2)
    with left:
        compare("employment_rate", data["comparison"]["employment_rate"], area, year, "labor-compare-employment")
    with right:
        compare("unemployment_rate", data["comparison"]["unemployment_rate"], area, year, "labor-compare-unemployment")
    finish(data)


render()
