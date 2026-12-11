"""Sidebar navigation."""

from __future__ import annotations

import streamlit as st

PAGES = (
    "Dashboard",
    "Data Explorer",
    "Data Quality Report",
    "Cleaning Studio",
    "Export",
)


def render_sidebar() -> str:
    """Draw the sidebar and return the selected page name."""
    st.sidebar.markdown("### CleanSheet")
    st.sidebar.caption("Local data cleaning studio")
    page = st.sidebar.radio("Pages", PAGES, label_visibility="collapsed", key="page")
    st.sidebar.divider()
    frame = st.session_state.get("original_df")
    if frame is not None:
        st.sidebar.caption(st.session_state.get("filename", "dataset"))
        st.sidebar.caption(f"{len(frame):,} rows · {frame.shape[1]} columns")
        steps = st.session_state.get("operations") or []
        if steps:
            st.sidebar.caption(f"{len(steps)} cleaning step(s) on a working copy")
    else:
        st.sidebar.caption("No dataset loaded")
    st.sidebar.caption(
        "Uploads stay in this browser session. They are not stored or sent anywhere."
    )
    return str(page)
