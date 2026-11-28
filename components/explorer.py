"""Profiles and charts for the original table."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import (
    category_figures,
    correlation_figure,
    distribution_figures,
    missing_figure,
)
from components.data_tables import show_profiles
from modules.data_profiler import profile_dataframe


def render_explorer(frame: pd.DataFrame | None) -> None:
    st.title("Data Explorer")
    st.caption(
        "Profiles and charts are computed from the original upload. The table is not edited."
    )
    if frame is None:
        st.info("Load a CSV from the Dashboard to explore it.")
        return

    profiles = profile_dataframe(frame)
    st.subheader("Column profile")
    show_profiles(profiles)

    st.subheader("Charts")
    missing, distributions, categories, correlation = st.tabs(
        ["Missing", "Distributions", "Categories", "Correlation"]
    )
    with missing:
        figure = missing_figure(frame)
        if figure is None:
            st.caption("No columns to chart.")
        else:
            st.plotly_chart(figure, width="stretch")
    with distributions:
        figures = distribution_figures(frame)
        if not figures:
            st.caption("No numeric columns to chart.")
        for figure in figures:
            st.plotly_chart(figure, width="stretch")
    with categories:
        figures = category_figures(frame)
        if not figures:
            st.caption("No low-cardinality text columns to chart.")
        for figure in figures:
            st.plotly_chart(figure, width="stretch")
    with correlation:
        figure = correlation_figure(frame)
        if figure is None:
            st.caption("A correlation heatmap needs at least two numeric columns that vary.")
        else:
            st.plotly_chart(figure, width="stretch")
            st.caption(
                "Pearson correlation on the numeric columns as they are stored. "
                "Text is not coerced."
            )
