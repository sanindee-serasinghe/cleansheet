"""Upload, sample data, and a short summary of the original file."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from components.data_tables import show_preview, show_schema
from modules.file_handler import (
    FileLoadError,
    LoadedCSV,
    format_bytes,
    load_csv_bytes,
    load_csv_path,
)
from modules.quality_report import build_quality_report

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


def remember(loaded: LoadedCSV) -> None:
    """Store a deep copy as the immutable original for this session."""
    st.session_state["original_df"] = loaded.dataframe.copy(deep=True)
    st.session_state["filename"] = loaded.filename
    st.session_state["encoding"] = loaded.encoding
    st.session_state["file_size_bytes"] = loaded.file_size_bytes
    st.session_state["memory_bytes"] = loaded.memory_bytes
    st.session_state["operations"] = []
    st.session_state.pop("pending_key", None)
    st.session_state.pop("pending_result", None)
    st.session_state.pop("pending_error", None)


def render_dashboard() -> None:
    st.title("CleanSheet")
    st.caption(
        "Find data problems before you fix them. Detection only flags issues "
        "and suggests a review. It does not change the file."
    )

    with st.container(border=True):
        st.subheader("Load data")
        # Callbacks run before the script, so the sidebar sees the new table
        # on the same run that loaded it.
        st.file_uploader(
            "Upload a CSV",
            type=["csv"],
            accept_multiple_files=False,
            key="csv_uploader",
            on_change=_on_upload,
        )
        if st.session_state.get("load_error"):
            st.error(st.session_state["load_error"])
        elif st.session_state.get("load_message"):
            st.success(st.session_state["load_message"])

        st.caption(
            "Or load a synthetic sample. These files are invented. They are not real customers."
        )
        left, right = st.columns(2)
        left.button(
            "Load customers sample",
            key="load_customers",
            width="stretch",
            on_click=_load_sample,
            args=("customers.csv",),
        )
        right.button(
            "Load sales sample",
            key="load_sales",
            width="stretch",
            on_click=_load_sample,
            args=("sales.csv",),
        )

    frame = st.session_state.get("original_df")
    if frame is None:
        st.info("Upload a CSV or load a sample to begin. Nothing is saved when you close the tab.")
        return

    _summary(frame)


def _load_sample(name: str) -> None:
    """Button callback. Only session state may be written from here."""
    try:
        loaded = load_csv_path(SAMPLE_DIR / name)
    except FileLoadError as exc:
        st.session_state["load_error"] = str(exc)
        st.session_state["load_message"] = None
        return
    _remember_upload_token()
    _store_success(loaded)


def _on_upload() -> None:
    """Uploader callback. A failed file does not replace the current table."""
    uploaded = st.session_state.get("csv_uploader")
    if uploaded is None:
        return
    token = (uploaded.name, uploaded.size)
    if st.session_state.get("upload_token") == token:
        return
    try:
        loaded = load_csv_bytes(uploaded.getvalue(), uploaded.name)
    except FileLoadError as exc:
        st.session_state["load_error"] = str(exc)
        st.session_state["load_message"] = None
        return
    st.session_state["upload_token"] = token
    _store_success(loaded)


def _remember_upload_token() -> None:
    uploaded = st.session_state.get("csv_uploader")
    if uploaded is None:
        st.session_state["upload_token"] = None
        return
    st.session_state["upload_token"] = (uploaded.name, uploaded.size)


def _store_success(loaded: LoadedCSV) -> None:
    remember(loaded)
    st.session_state["load_error"] = None
    st.session_state["load_message"] = f"Loaded {loaded.filename} ({loaded.encoding})."


def _summary(frame: pd.DataFrame) -> None:
    report = build_quality_report(frame)
    st.subheader(st.session_state.get("filename", "Dataset"))
    st.caption(
        f"Encoding {st.session_state.get('encoding', 'unknown')}. "
        "The original table is kept in this session and is not edited by the pages that follow."
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Rows", f"{report.rows:,}")
    c2.metric("Columns", f"{report.columns:,}")
    c3.metric("Size in memory", format_bytes(int(st.session_state.get("memory_bytes", 0))))
    c4.metric("Quality score", f"{report.score:.1f}")
    st.caption(
        f"File size {format_bytes(int(st.session_state.get('file_size_bytes', 0)))}. "
        "The quality score is a heuristic. Open the Data Quality Report for the formula."
    )

    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Missing cells", f"{report.missing_cells:,}")
    d2.metric("Duplicate rows", f"{report.duplicate_rows:,}")
    d3.metric("Formatting columns", f"{report.formatting_columns:,}")
    d4.metric("Type columns", f"{report.type_columns:,}")

    st.subheader("Columns")
    show_schema(frame)
    st.subheader("Preview")
    show_preview(frame, 20)
