"""CleanSheet, a local data cleaning studio.

Run with ``streamlit run app.py``. The original upload is stored in
``st.session_state`` and the pages only read it.
"""

from __future__ import annotations

import streamlit as st

from components.dashboard import render_dashboard
from components.explorer import render_explorer
from components.placeholders import render_cleaning, render_export
from components.quality_page import render_quality
from components.sidebar import render_sidebar

_CSS = """
<style>
.stApp {
  background: #f6f7f9;
  color: #1f2933;
}
section[data-testid="stSidebar"] {
  background: #ffffff;
  border-right: 1px solid #e6e8ee;
}
div[data-testid="stMetric"] {
  background: #ffffff;
  border: 1px solid #e6e8ee;
  border-radius: 12px;
  padding: 0.55rem 0.75rem;
}
div[data-testid="stExpander"] {
  background: #ffffff;
  border-radius: 12px;
}
.block-container {
  padding-top: 1.4rem;
  max-width: 1180px;
}
h1, h2, h3 {
  letter-spacing: -0.02em;
  color: #1f2933;
}
</style>
"""


def main() -> None:
    st.set_page_config(
        page_title="CleanSheet",
        page_icon="CS",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_CSS, unsafe_allow_html=True)
    page = render_sidebar()
    frame = st.session_state.get("original_df")
    if page == "Dashboard":
        render_dashboard()
    elif page == "Data Explorer":
        render_explorer(frame)
    elif page == "Data Quality Report":
        render_quality(frame)
    elif page == "Cleaning Studio":
        render_cleaning()
    elif page == "Export":
        render_export()


main()
