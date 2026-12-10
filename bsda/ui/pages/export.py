import streamlit as st
from duckdb import Error
from plotly.io import from_json
from bsda.analytics.profiles import series
from bsda.schema import NAMES, REGION
from bsda.ui.components import page_heading, provenance, result_state
from bsda.ui.components.lab import figure, plot
from bsda.ui.components.charts import chart_theme
from bsda.ui.components.workspace import download_rows, records_table
from bsda.ui.services.downloads import chart_html, filename
from bsda.ui.services.geographic import load_map
from bsda.ui.services.overview import verified_provider
from bsda.ui.services.provinces import provider_key

page_heading("Export Center", "Prepare in-memory exports of verified synthetic data and offline Plotly charts.",
             "BSDA / DATA WORKSPACE")
st.caption("For filtered dataset extracts or generated previews, use the downloads on their respective pages.")
product = st.radio("Export product", ("Historical series", "Provincial map"), horizontal=True)
field = st.selectbox("Indicator", ("population", "real_gdp", "poverty_incidence_families"),
                     format_func=lambda f: f.replace("_", " ").capitalize())
area = (st.selectbox("Area", (REGION, *(g for g in NAMES if g != REGION)), format_func=NAMES.get)
        if product == "Historical series" else None)
signature = (product, field, area)
if st.button("Prepare export"):
    try:
        with st.spinner("Preparing verified data and offline chart…", show_time=True):
            key = provider_key()
            if area is None:
                fig, result = load_map(key, field, None, "Choropleth", "2025", "light")
                rows = [{k: v for k, v in r.items() if k != "point"} for r in result.records if r["period"] == "2025"]
                origin = result.data_provenance
                metadata = dict(unit=result.unit, price_basis=result.price_basis, frequency="annual",
                                provenance=origin, boundary=result.boundary_provenance)
            else:
                result = series(verified_provider(key), field, scope="regional" if area == REGION else "provincial",
                                geo_ids=(area,)).to_dict()
                rows = result["records"]
                origin = result["provenance"]
                metadata = dict(unit=result["unit"], price_basis=result["price_basis"], frequency="annual", provenance=origin)
                fig = figure().add_scatter(x=[r["period"] for r in rows], y=[r["value"] for r in rows],
                                           mode="lines+markers", connectgaps=False)
            title = "Synthetic " + field.replace("_", " ") + (f" · {NAMES[area]}" if area else " · provincial map · 2025")
            attribution = metadata.get("boundary", {}).get("attribution")
            # Visible text also accompanies browser PNG snapshots.
            fig.update_layout(title=title, yaxis_title=metadata["unit"] if area else None,
                              margin=dict(b=115 if attribution else 70))
            fig.add_annotation(text=("Synthetic demonstration · not official statistics" +
                                     ("<br>geoBoundaries · CC BY 3.0 IGO · 2020 · simplified display" if attribution else "")),
                               x=.5, y=-.20 if attribution else -.16, xref="paper", yref="paper", showarrow=False)
            document = chart_html(fig, title, metadata)
            st.session_state.export_prepared = (signature, rows, metadata, fig.to_json(), document, title,
                                                result.to_dict() if area is None else result)
    except (OSError, ValueError, Error, KeyError):
        st.error("Unavailable: the selected export could not be prepared.")
if "export_prepared" not in st.session_state or st.session_state.export_prepared[0] != signature:
    st.info("Prepare the selected product to preview it and enable downloads.")
    st.stop()
_, rows, metadata, spec, document, title, result = st.session_state.export_prepared
if not result_state(result):
    st.stop()
if metadata.get("boundary"):
    st.caption(metadata["boundary"]["attribution"])
    st.caption(metadata["boundary"]["vintage_notice"])
colors = chart_theme()
preview = from_json(spec)
preview.update_layout(template=colors["template"], paper_bgcolor=colors["paper_bgcolor"],
                      plot_bgcolor=colors["plot_bgcolor"], font=dict(color=colors["ink"], family="system-ui, sans-serif"))
if metadata.get("boundary"):
    for shape in preview.layout.shapes:
        shape.line.color = colors["ink"]
st.plotly_chart(preview, width="stretch", theme=None, key="export-chart",
                config={"displaylogo": False, "displayModeBar": True,
                        "toImageButtonOptions": {"format": "png", "filename": filename(field, "png").removesuffix(".png")}})
st.caption("Use the chart toolbar camera for browser-side PNG. HTML includes bundled Plotly and full metadata.")
fields = tuple(rows[0])
with st.expander("View export records"):
    records_table(title, fields, rows)
download_rows(f"center-{field}", fields, rows, metadata)
st.download_button("Download offline HTML", document, filename(field, "html"), "text/html", on_click="ignore")
provenance({"provenance": metadata["provenance"]})
