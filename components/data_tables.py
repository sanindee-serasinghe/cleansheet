"""Read-only tables. ``st.dataframe`` does not write back into the original."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from modules.data_profiler import ColumnProfile, preview_frame, profiles_to_frame


def show_schema(frame: pd.DataFrame) -> None:
    schema = pd.DataFrame(
        {
            "column": [str(column) for column in frame.columns],
            "dtype": [str(dtype) for dtype in frame.dtypes],
        }
    )
    st.dataframe(schema, hide_index=True, width="stretch")


def show_preview(frame: pd.DataFrame, rows: int = 20) -> None:
    preview = preview_frame(frame, rows)
    st.caption(f"First {len(preview)} of {len(frame)} rows. This is a copy of the original.")
    st.dataframe(preview, width="stretch")


def show_profiles(profiles: list[ColumnProfile]) -> None:
    table = profiles_to_frame(profiles)
    if table.empty:
        st.caption("No columns to profile.")
        return
    display = table.copy()
    for column in ("missing_pct", "minimum", "maximum", "mean", "median", "std"):
        display[column] = display[column].map(_round)
    st.dataframe(display, hide_index=True, width="stretch")
    st.caption(
        "Duplicate count is the number of extra copies of a non-null value. "
        "High counts are normal for categories such as city or product. "
        "Numeric summaries use pandas describe (sample standard deviation)."
    )


def _round(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    return round(float(value), 2)
