"""Data quality report. Flags and suggestions only."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import score_gauge
from modules.issue_detector import (
    detect_duplicates,
    detect_formatting,
    detect_invalid_values,
    detect_missing,
    detect_type_issues,
)
from modules.outlier_detector import (
    DEFAULT_IQR_K,
    DEFAULT_Z_THRESHOLD,
    MIN_NUMERIC_VALUES,
    column_skip_reason,
    detect_outliers,
)
from modules.quality_report import WEIGHTS, build_quality_report


def render_quality(frame: pd.DataFrame | None) -> None:
    st.title("Data Quality Report")
    st.caption(
        "Counts, a heuristic score, and suggested fixes. Nothing on this page changes the dataset."
    )
    if frame is None:
        st.info("Load a CSV from the Dashboard to score it.")
        return

    report = build_quality_report(frame)
    left, right = st.columns([1, 1.4])
    with left:
        st.plotly_chart(score_gauge(report.score), width="stretch")
    with right:
        st.markdown("**This score is a heuristic.**")
        st.write(report.formula)
        for note in report.notes:
            st.caption(note)

    c1, c2, c3 = st.columns(3)
    c1.metric("Rows", f"{report.rows:,}")
    c2.metric("Columns", f"{report.columns:,}")
    c3.metric("Missing cells", f"{report.missing_cells:,}")
    c4, c5, c6 = st.columns(3)
    c4.metric("Duplicate rows", f"{report.duplicate_rows:,}")
    c5.metric("Formatting columns", f"{report.formatting_columns:,}")
    c6.metric("Type columns", f"{report.type_columns:,}")
    st.metric("Potential outliers", f"{report.outlier_values:,}")
    st.caption(
        f"{report.rows_in_duplicate_groups:,} rows belong to a duplicated full-row group "
        f"(the duplicate-row metric counts only the extra copies). "
        f"Outliers are IQR k=1.5 on {report.suitable_numeric_columns} suitable numeric "
        f"column(s), across {report.outlier_columns} column(s)."
    )

    with st.expander("How the penalty is weighted", expanded=False):
        weight_table = pd.DataFrame(
            {
                "component": list(WEIGHTS),
                "weight": [WEIGHTS[name] for name in WEIGHTS],
                "rate": [round(report.rates[name], 4) for name in WEIGHTS],
                "points deducted": [round(report.penalties[name], 2) for name in WEIGHTS],
            }
        )
        st.dataframe(weight_table, hide_index=True, width="stretch")
        st.markdown(
            """
* **missing_rate** = missing cells / (rows x columns)
* **duplicate_rate** = extra full-row copies / rows
* **formatting_rate** = columns with a spacing or variant-label issue / columns
* **type_rate** = columns with a type inconsistency / columns
* **outlier_rate** = IQR outliers (k = 1.5) / non-null values in suitable numeric columns

A rate is 0 when its denominator is 0. Weights sum to 100.
The result is clamped to 0-100 and rounded to one decimal.
            """
        )

    missing_tab, duplicate_tab, format_tab, type_tab, outlier_tab, invalid_tab = st.tabs(
        ["Missing", "Duplicates", "Formatting", "Types", "Outliers", "Invalid"]
    )
    with missing_tab:
        _missing(frame)
    with duplicate_tab:
        _duplicates(frame)
    with format_tab:
        _formatting(frame)
    with type_tab:
        _types(frame)
    with outlier_tab:
        _outliers(frame)
    with invalid_tab:
        _invalid(frame)


def _missing(frame: pd.DataFrame) -> None:
    findings = detect_missing(frame)
    if not findings:
        st.success("No missing values.")
        return
    table = pd.DataFrame(
        {
            "column": [item.column for item in findings],
            "missing": [item.count for item in findings],
            "percent": [round(item.percent, 2) for item in findings],
            "example row indexes": [_join(item.row_indices) for item in findings],
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Missing cells are flagged with isna. They are not filled.")


def _duplicates(frame: pd.DataFrame) -> None:
    full = detect_duplicates(frame)
    st.markdown("**Full rows**")
    st.write(
        f"{full.extra_row_count} extra copies. "
        f"{full.rows_in_duplicate_groups} rows belong to a duplicated group. "
        "Nothing is deleted."
    )
    if full.sample_groups:
        st.caption("Example groups, by row index: " + _groups(full.sample_groups))

    st.markdown("**Selected columns**")
    st.caption(
        "Choose the columns that should identify a repeated record. This only reports matches."
    )
    selected = st.multiselect(
        "Columns",
        [str(column) for column in frame.columns],
        key="duplicate_subset",
    )
    if not selected:
        st.caption("Select one or more columns to check duplicates on that subset.")
        return
    subset = detect_duplicates(frame, subset=selected)
    st.write(
        f"{subset.extra_row_count} extra copies on {', '.join(selected)}. "
        f"{subset.rows_in_duplicate_groups} rows share that key."
    )
    if subset.sample_groups:
        st.caption("Example groups, by row index: " + _groups(subset.sample_groups))


def _formatting(frame: pd.DataFrame) -> None:
    findings = detect_formatting(frame)
    if not findings:
        st.success("No spacing or variant-label issues in text columns.")
        return
    rows = []
    for column in findings:
        if not column.groups and column.whitespace_count:
            rows.append(
                {
                    "column": column.column,
                    "normalised key": "",
                    "seen value": "",
                    "count": column.whitespace_count,
                    "suggested value": "",
                    "notes": "leading, trailing, or repeated spaces",
                }
            )
        for group in column.groups:
            notes = []
            if group.has_whitespace:
                notes.append("spacing")
            if group.has_mixed_case:
                notes.append("mixed case")
            for variant in group.variants:
                rows.append(
                    {
                        "column": column.column,
                        "normalised key": group.normalised_key,
                        "seen value": variant.raw,
                        "count": variant.count,
                        "suggested value": group.suggested,
                        "notes": ", ".join(notes),
                    }
                )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "The normalised key is the value with whitespace collapsed and case folded. "
        "The suggested value is the most common cleaned spelling, for review only."
    )


def _types(frame: pd.DataFrame) -> None:
    findings = detect_type_issues(frame)
    if not findings:
        st.success("No type inconsistencies in text columns.")
        return
    table = pd.DataFrame(
        {
            "column": [item.column for item in findings],
            "issue": [item.kind for item in findings],
            "summary": [item.summary for item in findings],
            "suggested conversion": [item.suggested_conversion for item in findings],
            "offending values": [_join(item.offending_values) for item in findings],
            "cleaned examples": [_join(item.cleaned_examples) for item in findings],
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("Suggested conversions are not applied. Offending values are shown as stored.")


def _outliers(frame: pd.DataFrame) -> None:
    st.caption(
        f"Only numeric columns with at least {MIN_NUMERIC_VALUES} non-null values "
        "and some variation are checked. Constant columns are skipped. "
        "Flagged values stay in the table."
    )
    method_label = st.radio("Method", ["IQR", "Z-score"], horizontal=True, key="outlier_method")
    if method_label == "IQR":
        threshold = st.slider("IQR multiplier (k)", 0.5, 5.0, DEFAULT_IQR_K, 0.1)
        method = "iqr"
    else:
        threshold = st.slider("Z-score threshold", 1.0, 5.0, DEFAULT_Z_THRESHOLD, 0.1)
        method = "zscore"

    findings = detect_outliers(frame, method=method, threshold=float(threshold))
    skipped = []
    for column in frame.columns:
        reason = column_skip_reason(frame[column])
        if reason is not None and reason != "not numeric":
            skipped.append(f"{column}: {reason}")
    if skipped:
        st.caption("Skipped: " + "; ".join(skipped))
    if not findings:
        st.info(
            "No outliers under this rule. That can mean the column is clean, "
            "or that the method cannot see them."
        )
        return
    st.caption(findings[0].explanation)
    table = pd.DataFrame(
        {
            "column": [item.column for item in findings],
            "method": [item.method for item in findings],
            "threshold": [item.threshold for item in findings],
            "lower fence": [round(item.lower, 4) for item in findings],
            "upper fence": [round(item.upper, 4) for item in findings],
            "flagged values": [item.count for item in findings],
            "example values": [_join(item.values) for item in findings],
            "example row indexes": [_join(item.row_indices) for item in findings],
        }
    )
    st.dataframe(table, hide_index=True, width="stretch")
    for item in findings[1:]:
        st.caption(item.explanation)


def _invalid(frame: pd.DataFrame) -> None:
    findings = detect_invalid_values(frame)
    if not findings:
        st.success("No invalid emails in email-like columns.")
        return
    rows = []
    for column in findings:
        for index, value in column.examples:
            rows.append(
                {
                    "column": column.column,
                    "row index": index,
                    "value": value,
                    "rule": column.rule,
                    "pattern": column.pattern,
                }
            )
        if column.count > len(column.examples):
            rows.append(
                {
                    "column": column.column,
                    "row index": "",
                    "value": f"{column.count - len(column.examples)} more",
                    "rule": column.rule,
                    "pattern": column.pattern,
                }
            )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "The email check is a simple pattern. It is not a full address validator. "
        "Values are not corrected."
    )


def _join(values: tuple[object, ...] | list[object]) -> str:
    return ", ".join(str(value) for value in values)


def _groups(groups: tuple[tuple[object, ...], ...]) -> str:
    rendered = ["[" + ", ".join(str(index) for index in group) + "]" for group in groups]
    return "; ".join(rendered)
