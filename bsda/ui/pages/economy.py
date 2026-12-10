import streamlit as st

from bsda.schema import SECTORS
from bsda.ui.components import result_state
from bsda.ui.components.socioeconomic import bars, begin, finish, metrics, trend


def render():
    page = begin("economy", "Economic Intelligence", "GDP and sector output, with separately labeled monthly and annual price measures.")
    if page is None:
        return
    _, year, month, sector, data = page
    metrics(data["kpis"], year, columns=2)
    st.caption("GDP growth is the relative year-over-year change in real GDP. GDP per person is nominal.")
    left, right = st.columns(2)
    with left:
        shares = data["sectors"]
        result_state(shares)
        by_sector = {r["sector"]: r["value"] for r in shares["records"]}
        bars(f"Nominal GDP composition · {year}", [(s, by_sector.get(s)) for s in SECTORS],
             shares["unit"], "econ-sectors")
    with right:
        trend(f"{sector} real output history", {"real_sector_output": data["sector_trend"]}, "econ-sector-trend", year)
    left, right = st.columns(2)
    with left:
        trend("Nominal GDP history", {"nominal_gdp": data["trends"]["nominal_gdp"]}, "econ-nominal", year)
    with right:
        trend("Real GDP history", {"real_gdp": data["trends"]["real_gdp"]}, "econ-real", year)

    period = f"{year}-{month:02}"
    st.subheader(f"Monthly prices · {period}", anchor=False)
    metrics(data["monthly_snapshot"], period, columns=2)
    monthly = data["monthly"]
    left, right = st.columns(2)
    with left:
        trend(f"Monthly CPI and food price index · {year}",
              {f: monthly[f] for f in ("consumer_price_index", "food_price_index")}, "econ-index", period)
    with right:
        trend(f"Monthly inflation rates · {year}",
              {f: monthly[f] for f in ("monthly_inflation_rate", "annual_inflation_rate")}, "econ-inflation", period)
    st.caption("Month-over-month compares the prior month. Monthly year-over-year compares the same month last year.")
    st.subheader("Annual-average inflation", anchor=False)
    st.caption("Compares consecutive annual mean CPI values, not December year-over-year inflation.")
    metrics({"annual_average_inflation_rate": data["annual_inflation"]}, year, columns=2)
    trend("Annual-average CPI inflation history",
          {"annual_average_inflation_rate": data["trends"]["annual_average_inflation_rate"]}, "econ-annual", year)
    finish(data)


render()
