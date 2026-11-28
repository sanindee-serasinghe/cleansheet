"""A 0-100 quality score. This is a heuristic, not a statistical test.

The score starts at 100 and subtracts five weighted rates. Each rate is
between 0 and 1, and the weights sum to 100, so the score stays in 0-100
when every rate is at its worst.

    score = clamp(100 - (
        30 * missing_rate
        + 25 * duplicate_rate
        + 15 * formatting_rate
        + 20 * type_rate
        + 10 * outlier_rate
    ), 0, 100)

* missing_rate: missing cells / (rows * columns). 0 when there are no cells.
* duplicate_rate: extra full-row copies / rows. The first copy is not counted.
  0 when there are no rows.
* formatting_rate: columns with a spacing or variant-label issue / columns.
* type_rate: columns with a type inconsistency / columns.
* outlier_rate: values flagged by the IQR rule with k=1.5, divided by the
  non-null values in suitable numeric columns. 0 when no column is suitable.

The outlier term always uses IQR with k=1.5, including when the page is
showing z-scores. That keeps the number still while the reader changes the
chart. A rate whose denominator is 0 is treated as 0: there is nothing of
that kind to penalise. An empty frame scores 100 and says so.

The weights are a product choice. Missing values and duplicate rows change
counts and joins, so they cost the most. Type problems silently break
aggregations. Formatting is real but usually recoverable. Outliers may be
genuine, so they cost the least and never cause a row to be removed.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from modules.issue_detector import detect_duplicates, detect_formatting, detect_type_issues
from modules.outlier_detector import (
    DEFAULT_IQR_K,
    detect_outliers,
    suitable_numeric_columns,
)

WEIGHTS: dict[str, int] = {
    "missing": 30,
    "duplicates": 25,
    "formatting": 15,
    "types": 20,
    "outliers": 10,
}

FORMULA_TEXT = (
    "score = clamp(100 - (30 * missing_rate + 25 * duplicate_rate "
    "+ 15 * formatting_rate + 20 * type_rate + 10 * outlier_rate), 0, 100). "
    "This is a heuristic. It is not a probability and it is not a measure of "
    "whether the table is fit for a model."
)


@dataclass(frozen=True)
class QualityReport:
    rows: int
    columns: int
    missing_cells: int
    duplicate_rows: int
    rows_in_duplicate_groups: int
    formatting_columns: int
    type_columns: int
    outlier_values: int
    outlier_columns: int
    suitable_numeric_columns: int
    score: float
    rates: dict[str, float]
    penalties: dict[str, float]
    weights: dict[str, int]
    formula: str
    notes: tuple[str, ...]


def build_quality_report(frame: pd.DataFrame) -> QualityReport:
    """Score ``frame`` without modifying it.

    Outliers in the score use the IQR rule with k=1.5.
    """
    rows, columns = frame.shape
    total_cells = rows * columns
    missing_cells = int(frame.isna().sum().sum()) if columns else 0
    duplicates = detect_duplicates(frame)
    formatting = detect_formatting(frame)
    types = detect_type_issues(frame)
    outliers = detect_outliers(frame, method="iqr", threshold=DEFAULT_IQR_K)
    suitable = suitable_numeric_columns(frame)

    outlier_values = sum(item.count for item in outliers)
    suitable_cells = 0
    for name in suitable:
        # A suitable column with IQR of 0 is skipped by the detector.
        # Leave it out of the denominator so a flat column does not dilute the rate.
        if any(item.column == name for item in outliers) or _iqr_spread(frame[name]):
            suitable_cells += int(frame[name].notna().sum())

    rates = {
        "missing": _rate(missing_cells, total_cells),
        "duplicates": _rate(duplicates.extra_row_count, rows),
        "formatting": _rate(len(formatting), columns),
        "types": _rate(len(types), columns),
        "outliers": _rate(outlier_values, suitable_cells),
    }
    penalties = {name: WEIGHTS[name] * rates[name] for name in WEIGHTS}
    raw = 100.0 - sum(penalties.values())
    score = round(min(100.0, max(0.0, raw)), 1)

    notes: list[str] = [
        "This score is a heuristic. Read the counts below before treating it as a verdict.",
        "Outliers in the score use IQR with k=1.5. The outlier section can show z-scores "
        "without changing this number.",
    ]
    if rows == 0 or columns == 0:
        notes.append("There are no cells to assess, so every rate is 0 and the score is 100.")
    if columns and not suitable:
        notes.append(
            "No numeric column was suitable for outlier checks, so the outlier penalty is 0."
        )

    return QualityReport(
        rows=rows,
        columns=columns,
        missing_cells=missing_cells,
        duplicate_rows=duplicates.extra_row_count,
        rows_in_duplicate_groups=duplicates.rows_in_duplicate_groups,
        formatting_columns=len(formatting),
        type_columns=len(types),
        outlier_values=outlier_values,
        outlier_columns=len(outliers),
        suitable_numeric_columns=len(suitable),
        score=score,
        rates=rates,
        penalties=penalties,
        weights=dict(WEIGHTS),
        formula=FORMULA_TEXT,
        notes=tuple(notes),
    )


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _iqr_spread(series: pd.Series) -> bool:
    present = series.dropna()
    if present.empty:
        return False
    q1 = float(present.quantile(0.25))
    q3 = float(present.quantile(0.75))
    return (q3 - q1) != 0
