"""BSDA V1.0 Streamlit entry point; local configuration binds to loopback."""

from pathlib import Path

import streamlit as st

from bsda.ui.components import synthetic_notice
from bsda.ui.services.routes import ROUTES


st.set_page_config(page_title="Bicol Data Observatory", page_icon="◈", layout="wide")
assets = Path(__file__).parent / "bsda" / "ui" / "assets"
st.logo(str(assets / "bsda-wordmark.svg"), size="large")
st.html(assets / "accessible.css")
groups = {
    section: [st.Page(f"bsda/ui/pages/{file}.py", title=title, url_path=slug, default=(slug == "overview"))
              for title, file, slug in pages]
    for section, pages in ROUTES.items()
}
with st.sidebar:
    st.divider()
    st.markdown("**Bicol Data Observatory**")
    st.caption("Observe. Analyze. Understand. · V1.0")
    st.button("Sync chart theme", help="After changing the native Streamlit theme, redraw charts without resetting filters.")
synthetic_notice()
st.navigation(groups, expanded=True).run()
