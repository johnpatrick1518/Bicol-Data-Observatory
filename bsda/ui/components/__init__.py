"""Shared, semantic dashboard components."""

from html import escape
import re

import streamlit as st

from ...analytics.catalog import INDICATORS
from ...schema import NOTICE


def page_heading(title, description, kicker=None):
    with st.container(key="bsda-heading", gap="small"):
        if kicker:
            st.html(f'<p class="bsda-kicker">{escape(kicker)}</p>')
        st.title(title, anchor=False)
        st.markdown(description)


def synthetic_notice():
    with st.container(key="bsda-disclosure"):
        st.caption("**SYNTHETIC DATA ONLY** · Independent simulation, not official statistics or evidence for policy decisions.",
                   help=NOTICE)


def boundary_attribution(result):
    metadata = result.get("boundary_provenance") or {}
    if metadata.get("attribution"):
        st.caption(metadata["attribution"])
    if metadata.get("vintage_notice"):
        st.caption(metadata["vintage_notice"])


def provenance(result):
    origin = result["provenance"]
    with st.expander("Data provenance"):
        st.write(f"Synthetic baseline · dataset {origin['dataset_version']} · seed {origin['simulation_seed']}")
        st.code(origin["generation_run_id"], language=None, wrap_lines=True)


def result_state(result):
    if result["status"] == "ok":
        return True
    message = "; ".join(result.get("reasons", ())) or "No observations for this selection."
    if result["status"] == "partial":
        st.warning("Partial coverage: " + message)
        return True
    st.info("Unavailable: " + message)
    return False


def loading(message="Loading verified synthetic observations…"):
    return st.spinner(message, show_time=True)


def error_notice():
    st.error("Data unavailable · Verified synthetic data could not be loaded. Retry or contact the project maintainer.")


def format_value(value, unit, *, compact=False):
    if value is None:
        return "Unavailable"
    if unit == "percent":
        return f"{value:,.2f}%"
    if compact and "PHP" in unit:
        if abs(value) >= 1e9:
            return f"₱{value / 1e9:,.2f}B"
        return f"₱{value:,.0f}"
    return f"{value:,}" if type(value) is int else f"{value:,.2f}"


def metric_card(label, value, context):
    st.metric(label, value, border=False)
    st.caption(context)


def kpi(field, result, reference_year):
    spec = INDICATORS[field]
    rows = result["records"]
    number = rows[0]["value"] if rows else None
    label = {"average_family_income": "Average family income",
             "poverty_incidence_families": "Family poverty incidence"}.get(field, spec.label)
    with st.container(border=True):
        metric_card(label, format_value(number, spec.unit, compact=True),
                    f"{reference_year} · {spec.unit}" + (" · B = billion" if field == "real_gdp" else ""))


def data_table(caption, headings, rows):
    """Semantic HTML alternative for keyboard and assistive-technology users."""
    entries_raw = [tuple(map(str, row)) for row in rows]
    numeric = re.compile(r"(?:₱|[-−+])?[\d,]+(?:\.\d+)?%?")
    aligned = {i for i in range(len(headings)) if any(numeric.fullmatch(row[i]) for row in entries_raw)
               and all(row[i] in {"Unavailable", "—", "Unranked"} or numeric.fullmatch(row[i]) for row in entries_raw)}
    def classes(i):
        return ' class="bsda-number"' if i in aligned else ""
    header = "".join(f"<th scope='col'{classes(i)}>{escape(str(h))}</th>" for i, h in enumerate(headings))
    entries = []
    for a, *b in entries_raw:
        row = f"<th scope='row'{classes(0)}>{escape(a)}</th>"
        row += "".join(f"<td{classes(i)}>{escape(v)}</td>" for i, v in enumerate(b, 1))
        entries.append(f"<tr>{row}</tr>")
    st.html(f"<div class='bsda-table-wrap' tabindex='0' role='region' aria-label='{escape(caption, quote=True)}'>"
            f"<table class='bsda-table'><caption>{escape(caption)}</caption>"
            f"<thead><tr>{header}</tr></thead><tbody>{''.join(entries)}</tbody></table></div>")
