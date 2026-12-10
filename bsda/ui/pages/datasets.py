import streamlit as st
from duckdb import Error
from bsda.analytics.explorer import Filter, OPS
from bsda.schema import TYPES, NAMES, PROVINCES, YEARS, MONTHS, REGION
from bsda.provider import unit
from bsda.analytical_provider import price_basis
from bsda.ui.components import page_heading, result_state, provenance, error_notice
from bsda.ui.components.workspace import DESCRIPTIONS, schema_table, records_table, download_rows
from bsda.ui.services.provinces import provider_key
from bsda.ui.services.workspace import dataset

page_heading("Dataset Explorer", "Read-only access to the verified seed-42 datasets.", "BSDA / DATA WORKSPACE")
table = st.selectbox("Dataset", tuple(TYPES), format_func=lambda t: t.replace("_", " ").capitalize())
st.caption(DESCRIPTIONS[table])
fields = tuple(TYPES[table])
left, right = st.columns(2)
scope = left.radio("Scope", ("provincial", "regional"), format_func=str.capitalize, horizontal=True)
areas = tuple(right.multiselect("Provinces", tuple(PROVINCES), format_func=NAMES.get)) if scope == "provincial" else (REGION,)
years = months = None
with st.expander("Filters and sorting", expanded=True):
    left, right = st.columns(2)
    if "year" in fields:
        years = tuple(left.multiselect("Years (empty means all)", YEARS)) or None
    if "month" in fields:
        months = tuple(right.multiselect("Months (empty means all)", MONTHS)) or None
    field = left.selectbox("Filter column", (None, *fields), format_func=lambda x: x or "No column", key=f"{table}-field")
    filters = ()
    if field:
        kind = TYPES[table][field]
        op = right.selectbox("Operator", (*OPS, "is_null", "is_not_null") if kind is not str else
                             ("eq", "ne", "is_null", "is_not_null"))
        if op.startswith("is_"):
            value = None
        elif kind is str:
            value = left.text_input("Text value", max_chars=100, key=f"{table}-{field}-text")
        else:
            value = left.number_input("Numeric value", value=kind(0), key=f"{table}-{field}-number")
        filters = (Filter(field, op, value),)
    sort = right.selectbox("Sort column", (None, *fields), format_func=lambda x: x or "Primary key", key=f"{table}-sort")
    direction = right.radio("Sort direction", ("asc", "desc"), format_func=lambda d: "Ascending" if d == "asc" else "Descending")
try:
    result = dataset(provider_key(), table, scope, areas or None, years, months, filters,
                     ((sort, direction),) if sort else ())
except (ValueError, OSError, Error):
    error_notice()
    st.stop()
rows = result["records"]
st.subheader(f"{len(rows):,} matching rows", anchor=False)
st.caption(f"{result['details']['source_rows']:,} rows in geographic and period scope. Downloads include all matching rows, not just this page.")
if result_state(result):
    left, right = st.columns(2)
    size = left.selectbox("Rows per page", (10, 25, 50), index=1)
    page = right.selectbox("Page", range(1, (len(rows) + size - 1) // size + 1))
    records_table("Verified synthetic rows", fields, rows[(page-1)*size:page*size])
    download_rows(f"{table}-filtered", fields, rows, {"scope": scope, "dataset": table,
                  "units": {f: unit(f) for f in fields if unit(f)},
                  "price_bases": {f: price_basis(f) for f in fields if price_basis(f)}})
with st.expander("Schema and field types"):
    schema_table(table)
provenance(result)
