"""Before/after comparison, the audit log, and downloads."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
import streamlit as st

from modules.cleaning_pipeline import replay
from modules.exporters import (
    audit_log_csv,
    audit_log_json,
    export_filename,
    frame_to_csv,
    quality_report_json,
    quality_report_markdown,
)
from modules.quality_report import build_quality_report


def render_export() -> None:
    st.title("Export")
    st.caption(
        "Compare the original upload with the working copy, read the audit log, "
        "and download exactly the steps you applied. The original is not replaced."
    )
    original = st.session_state.get("original_df")
    if original is None:
        st.info("Load a CSV from the Dashboard before exporting.")
        return
    if "operations" not in st.session_state:
        st.session_state["operations"] = []
    operations = list(st.session_state["operations"])
    cleaned = replay(original, [item.spec for item in operations])
    _comparison(original, cleaned)
    _changes(operations)
    _log(operations)
    _downloads(original, cleaned, operations)


def _comparison(original: pd.DataFrame, cleaned: pd.DataFrame) -> None:
    st.subheader("Before and after")
    before = build_quality_report(original)
    after = build_quality_report(cleaned)
    labels = ["Rows", "Missing cells", "Duplicate rows", "Quality score"]
    original_values = [before.rows, before.missing_cells, before.duplicate_rows, before.score]
    cleaned_values = [after.rows, after.missing_cells, after.duplicate_rows, after.score]
    left, right = st.columns(2)
    for column, title, values in (
        (left, "Original", original_values),
        (right, "Cleaned", cleaned_values),
    ):
        column.markdown(f"**{title}**")
        metrics = column.columns(2)
        for index, label in enumerate(labels):
            value = values[index]
            shown = f"{value:.1f}" if isinstance(value, float) else f"{value:,}"
            metrics[index % 2].metric(label, shown)
    st.caption(
        "Duplicate rows are extra copies, not the first copy. "
        "The quality score is a heuristic and uses IQR with k = 1.5."
    )
    original_tab, cleaned_tab = st.tabs(["Original (first 20 rows)", "Cleaned (first 20 rows)"])
    with original_tab:
        st.dataframe(original.head(20), width="stretch")
    with cleaned_tab:
        st.dataframe(cleaned.head(20), width="stretch")


def _changes(operations: list[object]) -> None:
    st.subheader("What each step changed")
    if not operations:
        st.info(
            "No steps yet. The cleaned table is still the original. "
            "Add steps in the Cleaning Studio."
        )
        return
    rows = [
        {
            "step": index,
            "operation": item.name,
            "columns": ", ".join(item.columns) if item.columns else "(full row)",
            "rows affected": item.rows_affected,
            "cells affected": item.cells_affected,
            "when (UTC)": item.timestamp,
        }
        for index, item in enumerate(operations, start=1)
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _log(operations: list[object]) -> None:
    st.subheader("Audit log")
    st.caption(
        "Undo drops the last step and replays the rest from the original. Reset clears the log."
    )
    undo, reset = st.columns(2)
    if undo.button("Undo last step", key="undo_export", disabled=not operations, width="stretch"):
        st.session_state["operations"] = list(operations)[:-1]
        st.session_state.pop("pending_key", None)
        st.rerun()
    if reset.button(
        "Reset to original",
        key="reset_export",
        disabled=not operations,
        width="stretch",
    ):
        st.session_state["operations"] = []
        st.session_state.pop("pending_key", None)
        st.rerun()
    if not operations:
        return
    detail = [
        {
            "when (UTC)": item.timestamp,
            "operation": item.name,
            "columns": ", ".join(item.columns) if item.columns else "(full row)",
            "method": item.method,
            "parameters": dict(item.parameters),
            "rows affected": item.rows_affected,
            "cells affected": item.cells_affected,
            "summary": item.summary,
        }
        for item in operations
    ]
    st.dataframe(pd.DataFrame(detail), hide_index=True, width="stretch")


def _downloads(original: pd.DataFrame, cleaned: pd.DataFrame, operations: list[object]) -> None:
    st.subheader("Download")
    st.caption(
        "Text cells that start with =, +, -, @, a tab, or a carriage return are prefixed "
        "with an apostrophe in the CSV files, so a spreadsheet will not run them as formulas. "
        "Numeric columns are not prefixed, so a real negative number stays a number. "
        "JSON is not prefixed."
    )
    source = str(st.session_state.get("filename") or "dataset.csv")
    when = datetime.now(UTC)
    csv_name = export_filename(source, ".csv", when)
    report_md = export_filename(source, "_quality.md", when)
    report_json = export_filename(source, "_quality.json", when)
    audit_csv_name = export_filename(source, "_audit.csv", when)
    audit_json_name = export_filename(source, "_audit.json", when)
    records = list(operations)
    csv_bytes = frame_to_csv(cleaned).encode("utf-8-sig")
    markdown = quality_report_markdown(source, original, cleaned, records, when=when)
    report = quality_report_json(source, original, cleaned, records, when=when)
    log_csv = audit_log_csv(records)
    log_json = audit_log_json(records)
    first, second, third = st.columns(3)
    first.download_button(
        "Cleaned CSV",
        data=csv_bytes,
        file_name=csv_name,
        mime="text/csv",
        width="stretch",
    )
    second.download_button(
        "Quality report (Markdown)",
        data=markdown,
        file_name=report_md,
        mime="text/markdown",
        width="stretch",
    )
    third.download_button(
        "Quality report (JSON)",
        data=report,
        file_name=report_json,
        mime="application/json",
        width="stretch",
    )
    fourth, fifth, _rest = st.columns(3)
    fourth.download_button(
        "Audit log (CSV)",
        data=log_csv,
        file_name=audit_csv_name,
        mime="text/csv",
        width="stretch",
    )
    fifth.download_button(
        "Audit log (JSON)",
        data=log_json,
        file_name=audit_json_name,
        mime="application/json",
        width="stretch",
    )
