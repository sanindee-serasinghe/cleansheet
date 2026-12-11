"""Cleaning Studio. Previews a step, then applies it to the working copy."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from modules.cleaning_common import CleaningError, OperationSpec, StepResult
from modules.cleaning_pipeline import (
    apply_operation,
    commit_operation,
    make_spec,
    replay,
)
from modules.text_cleaner import unique_text_values

_MISSING_HELP = {
    "drop": (
        "Drop a row when any selected column is missing. Use this when the row "
        "is unusable without those fields and you can afford to lose it. Do not "
        "drop rows when the missingness itself matters."
    ),
    "mean": (
        "Fill with the mean. Reasonable for a numeric column that is roughly "
        "symmetric and not dominated by outliers. The mean is pulled by extreme "
        "values, and an integer column becomes float."
    ),
    "median": (
        "Fill with the median. Prefer this when the column is skewed or has "
        "outliers, because one huge value does not set the fill."
    ),
    "mode": (
        "Fill with the most common value. The usual choice for categories. "
        "If several values tie, the first in sorted order is used."
    ),
    "custom": (
        "Fill with a sentinel you choose, such as Unknown or 0. A numeric "
        "column only accepts a number."
    ),
}


def render_cleaning() -> None:
    st.title("Cleaning Studio")
    st.caption(
        "The original upload is never edited. Steps are previewed, then applied "
        "to a working copy that can be undone or reset."
    )
    original = st.session_state.get("original_df")
    if original is None:
        st.info(
            "Load a CSV from the Dashboard. "
            "Nothing is cleaned until you preview a step and apply it."
        )
        return
    _ensure_log()
    operations = list(st.session_state["operations"])
    working = replay(original, [item.spec for item in operations])
    _status(original, working, len(operations))
    _history_buttons(operations)

    missing, duplicates, text, types, outliers = st.tabs(
        ["Missing", "Duplicates", "Text", "Types", "Outliers"]
    )
    with missing:
        _missing_tab(working, operations)
    with duplicates:
        _duplicate_tab(working, operations)
    with text:
        _text_tab(working, operations)
    with types:
        _type_tab(working, operations)
    with outliers:
        _outlier_tab(working, operations)


def _ensure_log() -> None:
    if "operations" not in st.session_state:
        st.session_state["operations"] = []


def _status(original: pd.DataFrame, working: pd.DataFrame, steps: int) -> None:
    first, second, third = st.columns(3)
    first.metric("Original rows", f"{len(original):,}")
    second.metric("Working rows", f"{len(working):,}")
    third.metric("Steps applied", f"{steps:,}")


def _history_buttons(operations: list[object]) -> None:
    undo, reset = st.columns(2)
    if undo.button("Undo last step", key="undo_clean", disabled=not operations, width="stretch"):
        st.session_state["operations"] = list(operations)[:-1]
        st.session_state.pop("pending_key", None)
        st.rerun()
    if reset.button(
        "Reset to original",
        key="reset_clean",
        disabled=not operations,
        width="stretch",
    ):
        st.session_state["operations"] = []
        st.session_state.pop("pending_key", None)
        st.rerun()


def _missing_tab(working: pd.DataFrame, operations: list[object]) -> None:
    columns = _column_picker(working, "missing_columns", "Columns with missing values to treat")
    method = st.selectbox(
        "Method",
        ["drop", "mean", "median", "mode", "custom"],
        format_func=lambda item: {
            "drop": "Drop rows",
            "mean": "Fill with mean",
            "median": "Fill with median",
            "mode": "Fill with mode",
            "custom": "Fill with a custom value",
        }[item],
        key="missing_method",
    )
    st.caption(_MISSING_HELP[method])
    parameters: dict[str, str] = {}
    if method == "custom":
        parameters["custom"] = st.text_input("Custom fill value", key="missing_custom")
    spec = make_spec("missing", columns, method, **parameters)
    _preview_apply(working, operations, spec, "missing")


def _duplicate_tab(working: pd.DataFrame, operations: list[object]) -> None:
    st.caption(
        "Extra copies are removed and the first row for each key stays. "
        "The preview lists the rows that would go."
    )
    choice = st.radio("Identity", ["Full row", "Selected columns"], horizontal=True, key="dup_mode")
    if choice == "Full row":
        spec = make_spec("duplicates", (), "full")
    else:
        columns = _column_picker(working, "dup_columns", "Columns that identify a duplicate")
        spec = make_spec("duplicates", columns, "subset")
    _preview_apply(working, operations, spec, "duplicates")


def _text_tab(working: pd.DataFrame, operations: list[object]) -> None:
    columns = _column_picker(working, "text_columns", "Text columns")
    method = st.radio(
        "Text step",
        ["strip", "lower", "upper", "title", "map"],
        format_func=lambda item: {
            "strip": "Strip spaces",
            "lower": "Lowercase",
            "upper": "Uppercase",
            "title": "Title case",
            "map": "Reviewed mapping",
        }[item],
        horizontal=True,
        key="text_method",
    )
    if method == "strip":
        st.caption(
            "Removes leading and trailing spaces. It does not change case or internal words."
        )
    elif method == "title":
        st.caption(
            "Capitalises each word. Read the preview: names such as McDonald will look wrong."
        )
    parameters: dict[str, str] = {}
    if method == "map":
        st.caption("Edit the replacement column. Only values you change are rewritten.")
        mapping = _mapping_editor(working, columns)
        parameters["mapping"] = json.dumps(mapping)
    spec = make_spec("text", columns, method, **parameters)
    _preview_apply(working, operations, spec, "text")


def _type_tab(working: pd.DataFrame, operations: list[object]) -> None:
    columns = _column_picker(working, "type_columns", "Columns to convert")
    target = st.selectbox(
        "Convert to",
        ["int", "float", "string", "datetime"],
        format_func=lambda item: {
            "int": "Integer (nullable Int64)",
            "float": "Float",
            "string": "Text",
            "datetime": "Datetime",
        }[item],
        key="convert_target",
    )
    st.caption(
        "Values that cannot be converted are listed below. They become missing only if you apply. "
        "1.5 is not silently truncated to 1. "
        "Currency text such as '12.50 USD' is not parsed as a float here."
    )
    spec = make_spec("convert", columns, target)
    _preview_apply(working, operations, spec, "convert")


def _outlier_tab(working: pd.DataFrame, operations: list[object]) -> None:
    st.caption(
        "Keeping outliers is the default. Nothing is removed unless you preview a removal "
        "or a cap and then apply it. Removal uses IQR with k = 1.5, or a z-score of 3."
    )
    action = st.radio(
        "Treatment",
        ["keep", "remove", "cap"],
        format_func=lambda item: {
            "keep": "Keep outliers",
            "remove": "Remove flagged rows",
            "cap": "Cap at percentiles",
        }[item],
        horizontal=True,
        key="outlier_action",
    )
    if action == "keep":
        st.info("No step is added. Flagged values stay in the working copy.")
        return
    columns = _column_picker(working, "outlier_columns", "Numeric columns")
    if action == "remove":
        rule = st.radio(
            "Rule",
            ["iqr", "zscore"],
            format_func=lambda item: "IQR (k = 1.5)" if item == "iqr" else "Z-score (threshold 3)",
            horizontal=True,
            key="outlier_rule",
        )
        st.caption(
            "IQR fences come from the middle half of the data. A z-score uses the mean "
            "and the sample standard deviation, which the extreme values themselves pull."
        )
        spec = make_spec("outliers", columns, "remove", rule=rule)
    else:
        lower = st.number_input(
            "Lower percentile",
            min_value=0.0,
            max_value=49.0,
            value=5.0,
            step=1.0,
            key="cap_lower",
        )
        upper = st.number_input(
            "Upper percentile",
            min_value=51.0,
            max_value=100.0,
            value=95.0,
            step=1.0,
            key="cap_upper",
        )
        st.caption(
            "Values outside those percentiles are pulled in to the bound. The row stays. "
            "This is Winsorisation, not deletion."
        )
        spec = make_spec("outliers", columns, "cap", lower=str(lower), upper=str(upper))
    _preview_apply(working, operations, spec, "outliers")


def _column_picker(frame: pd.DataFrame, key: str, label: str) -> tuple[str, ...]:
    selected = st.multiselect(label, [str(column) for column in frame.columns], key=key)
    return tuple(selected)


def _mapping_editor(frame: pd.DataFrame, columns: tuple[str, ...]) -> dict[str, str]:
    if not columns:
        st.caption("Select text columns to see their values.")
        return {}
    values: list[str] = []
    seen: set[str] = set()
    for column in columns:
        for value in unique_text_values(frame[column]):
            if value not in seen:
                seen.add(value)
                values.append(value)
    if len(values) >= 80:
        st.warning(
            "Only the first 80 distinct values are listed. "
            "Narrow the column selection to map the rest."
        )
    table = pd.DataFrame({"current value": values, "replace with": values})
    edited = st.data_editor(
        table,
        disabled=["current value"],
        hide_index=True,
        width="stretch",
        key="category_map_" + "_".join(columns),
    )
    mapping: dict[str, str] = {}
    for _, row in edited.iterrows():
        current = str(row["current value"])
        replacement = str(row["replace with"])
        if current != replacement:
            mapping[current] = replacement
    return mapping


def _preview_apply(
    working: pd.DataFrame,
    operations: list[object],
    spec: OperationSpec,
    scope: str,
) -> None:
    token = _token(spec)
    if st.button("Preview impact", key=f"preview_{scope}", width="stretch"):
        try:
            result = apply_operation(working, spec)
        except CleaningError as exc:
            st.session_state["pending_key"] = None
            st.session_state["pending_error"] = str(exc)
            st.session_state["pending_error_scope"] = scope
        else:
            st.session_state["pending_key"] = token
            st.session_state["pending_result"] = result
            st.session_state["pending_error"] = None
    same_scope = st.session_state.get("pending_error_scope") == scope
    pending_error = st.session_state.get("pending_error")
    if same_scope and pending_error and not st.session_state.get("pending_key"):
        st.error(pending_error)
    if st.session_state.get("pending_key") != token:
        st.caption(
            "Preview this step before applying it. "
            "Changing the controls clears the previous preview."
        )
        return
    result = st.session_state.get("pending_result")
    if not isinstance(result, StepResult):
        return
    _show_result(result)
    label = "Apply this step"
    if result.errors_total:
        label = "Apply anyway. Failed values become missing"
    if st.button(label, key=f"apply_{scope}", type="primary", width="stretch"):
        try:
            _, record = commit_operation(working, spec)
        except CleaningError as exc:
            st.error(str(exc))
            return
        st.session_state["operations"] = [*operations, record]
        st.session_state["pending_key"] = None
        st.session_state.pop("pending_result", None)
        st.rerun()


def _show_result(result: StepResult) -> None:
    st.markdown(result.summary)
    left, right = st.columns(2)
    left.metric("Rows affected", f"{result.rows_affected:,}")
    right.metric("Cells affected", f"{result.cells_affected:,}")
    for note in result.notes:
        st.caption(note)
    if result.errors_total:
        st.warning(
            f"{result.errors_total} value(s) would become missing. The table lists the first ones."
        )
        st.dataframe(
            pd.DataFrame(result.errors, columns=["row index", "column", "value"]),
            hide_index=True,
            width="stretch",
        )
    if result.sample_before.empty and result.sample_after.empty:
        st.caption("No sample rows to show.")
        return
    before, after = st.columns(2)
    before.markdown("**Before**")
    before.dataframe(result.sample_before, width="stretch")
    after.markdown("**After**")
    if result.sample_after.empty:
        after.caption("These rows would be removed.")
    else:
        after.dataframe(result.sample_after, width="stretch")


def _token(spec: OperationSpec) -> str:
    payload = {
        "kind": spec.kind,
        "columns": list(spec.columns),
        "method": spec.method,
        "parameters": list(spec.parameters),
    }
    return json.dumps(payload, sort_keys=True)
