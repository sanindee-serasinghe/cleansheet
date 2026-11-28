"""Pages that later phases will fill in."""

from __future__ import annotations

import streamlit as st


def render_cleaning() -> None:
    st.title("Cleaning Studio")
    st.info("Coming in phase 4.")
    st.write(
        "Phases 1 to 3 detect issues and suggest fixes. They never change your data. "
        "Applying a reviewed fix, and keeping a record of what changed, will live on this page."
    )


def render_export() -> None:
    st.title("Export")
    st.info("Coming in phase 5.")
    st.write(
        "You will be able to download a cleaned file and a short changelog from here. "
        "Nothing is exported yet. The upload remains in this session only and is not saved to disk."
    )
