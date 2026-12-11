"""Exports of the working copy, the quality report, and the audit log.

CSV formula injection: a text cell whose first character is ``=``, ``+``,
``-``, ``@``, a tab, or a carriage return is prefixed with an apostrophe.
Spreadsheets then treat the cell as text instead of a formula. Numeric
columns are written as numbers and are not prefixed, so a real value such as
``-12.5`` stays a number. The same prefix is applied to every field of the
audit-log CSV, because a column name from the upload can itself start with
``=``. JSON exports are not prefixed; JSON is not opened as a sheet of formulas.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from modules.cleaning_common import is_text_series
from modules.cleaning_pipeline import AppliedOperation
from modules.quality_report import FORMULA_TEXT, QualityReport, build_quality_report

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def neutralize_formula(value: object) -> object:
    """Prefix a dangerous string so a spreadsheet will not treat it as a formula."""
    if isinstance(value, str) and value[:1] in _DANGEROUS:
        return "'" + value
    return value


def frame_to_csv(frame: pd.DataFrame) -> str:
    """CSV text of ``frame`` with formula prefixes on text columns.

    The download button encodes this as UTF-8 with a BOM so a spreadsheet
    opens non-English text correctly.
    """
    safe = frame.copy()
    for column in safe.columns:
        if is_text_series(safe[column]):
            safe[column] = safe[column].map(neutralize_formula)
    return safe.to_csv(index=False)


def export_filename(source_name: str, suffix: str, when: datetime | None = None) -> str:
    """``customers_cleaned_20261211.csv`` style. The date is UTC."""
    stamp = (when or datetime.now(UTC)).strftime("%Y%m%d")
    stem = source_name.rsplit(".", 1)[0] if source_name else "dataset"
    cleaned = "".join(
        character if character.isalnum() or character in {"-", "_"} else "_" for character in stem
    )
    cleaned = cleaned.strip("_") or "dataset"
    return f"{cleaned}_cleaned_{stamp}{suffix}"


def quality_report_markdown(
    source_name: str,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    operations: list[AppliedOperation],
    *,
    when: datetime | None = None,
) -> str:
    """A readable before/after report. The score is still a heuristic."""
    before = build_quality_report(original)
    after = build_quality_report(cleaned)
    stamp = (when or datetime.now(UTC)).isoformat(timespec="seconds")
    lines = [
        "# CleanSheet data quality report",
        "",
        f"- Source file: {source_name or 'upload'}",
        f"- Generated (UTC): {stamp}",
        "",
        "This score is a heuristic. It is not a probability and it is not a "
        "measure of fitness for a model.",
        "",
        FORMULA_TEXT,
        "",
        "## Original",
        "",
        _report_block(before),
        "",
        "## Cleaned",
        "",
        _report_block(after),
        "",
        "## Steps",
        "",
    ]
    if not operations:
        lines.append("No cleaning steps were applied. The cleaned table is the original.")
    else:
        for number, operation in enumerate(operations, start=1):
            columns = ", ".join(operation.columns) if operation.columns else "(full row)"
            lines.append(
                f"{number}. {operation.name} on {columns} "
                f"({operation.rows_affected} rows, {operation.cells_affected} cells) "
                f"at {operation.timestamp}."
            )
            lines.append(f"   {operation.summary}")
    lines.append("")
    return "\n".join(lines)


def quality_report_json(
    source_name: str,
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    operations: list[AppliedOperation],
    *,
    when: datetime | None = None,
) -> str:
    """The same before/after facts as JSON."""
    before = build_quality_report(original)
    after = build_quality_report(cleaned)
    payload = {
        "source_file": source_name,
        "generated_at": (when or datetime.now(UTC)).isoformat(timespec="seconds"),
        "heuristic": True,
        "formula": FORMULA_TEXT,
        "original": _report_dict(before),
        "cleaned": _report_dict(after),
        "operations": [operation.as_dict() for operation in operations],
    }
    return json.dumps(payload, indent=2)


def audit_log_json(operations: list[AppliedOperation]) -> str:
    """The audit log as a JSON list, in application order."""
    return json.dumps([operation.as_dict() for operation in operations], indent=2)


def audit_log_csv(operations: list[AppliedOperation]) -> str:
    """The audit log as CSV, with the formula prefix applied to every field."""
    rows = []
    for operation in operations:
        record = operation.as_dict()
        columns = record["columns"]
        column_text = ", ".join(columns) if columns else "(full row)"  # type: ignore[arg-type]
        rows.append(
            {
                "timestamp": str(record["timestamp"]),
                "operation": str(record["operation"]),
                "columns": column_text,
                "method": str(record["method"]),
                "parameters": json.dumps(record["parameters"]),
                "rows_affected": record["rows_affected"],
                "cells_affected": record["cells_affected"],
                "summary": str(record["summary"]),
            }
        )
    if not rows:
        frame = pd.DataFrame(
            columns=[
                "timestamp",
                "operation",
                "columns",
                "method",
                "parameters",
                "rows_affected",
                "cells_affected",
                "summary",
            ]
        )
    else:
        frame = pd.DataFrame(rows)
    for column in frame.columns:
        frame[column] = frame[column].map(neutralize_formula)
    return frame.to_csv(index=False)


def _report_block(report: QualityReport) -> str:
    return "\n".join(
        [
            f"- Rows: {report.rows}",
            f"- Columns: {report.columns}",
            f"- Missing cells: {report.missing_cells}",
            f"- Duplicate rows (extra copies): {report.duplicate_rows}",
            f"- Quality score: {report.score}",
        ]
    )


def _report_dict(report: QualityReport) -> dict[str, object]:
    return {
        "rows": report.rows,
        "columns": report.columns,
        "missing_cells": report.missing_cells,
        "duplicate_rows": report.duplicate_rows,
        "formatting_columns": report.formatting_columns,
        "type_columns": report.type_columns,
        "outlier_values": report.outlier_values,
        "score": report.score,
    }
