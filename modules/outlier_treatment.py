"""Outlier treatment. Nothing is removed or capped unless this step is applied.

Removal reuses the phase 3 rule: IQR with k = 1.5, or a z-score with
threshold 3. Columns that are constant, non-numeric, or shorter than five
non-missing values are skipped, and the summary says so.

Capping pulls values in to the percentiles you choose. That is Winsorisation:
the row stays, and the extreme number is replaced by the bound. The bounds
are computed from the non-missing values only.
"""

from __future__ import annotations

import pandas as pd

from modules.cleaning_common import (
    CleaningError,
    StepResult,
    count_cell_changes,
    is_numeric_column,
    require_columns,
    sample_edit,
    sample_removed,
)
from modules.outlier_detector import (
    DEFAULT_IQR_K,
    DEFAULT_Z_THRESHOLD,
    column_skip_reason,
    full_outlier_mask,
)


def remove_outlier_rows(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    method: str = "iqr",
) -> StepResult:
    """Drop rows flagged in any selected column. Thresholds are the phase 3 defaults."""
    chosen = require_columns(frame, columns)
    if method not in {"iqr", "zscore"}:
        raise CleaningError("Choose IQR or z-score.")
    threshold = DEFAULT_IQR_K if method == "iqr" else DEFAULT_Z_THRESHOLD
    mask = pd.Series(False, index=frame.index)
    skipped: list[str] = []
    used: list[str] = []
    for column in chosen:
        series = frame[column]
        reason = column_skip_reason(series)
        if reason is not None:
            skipped.append(f"{column} ({reason})")
            continue
        mask = mask | full_outlier_mask(series, method=method, threshold=threshold)
        used.append(column)
    if not used:
        detail = "; ".join(skipped) if skipped else "none selected"
        raise CleaningError(
            f"None of the selected columns can be checked for outliers. Skipped: {detail}."
        )
    removed = frame.index[mask]
    result = frame.loc[~mask].copy()
    rows = int(mask.sum())
    label = "IQR k=1.5" if method == "iqr" else "z-score threshold 3"
    summary = (
        f"Remove {rows} row(s) flagged by {label} in {', '.join(used)}. "
        "A row is removed when any used column flags it."
    )
    notes = []
    if skipped:
        notes.append("Skipped: " + "; ".join(skipped) + ".")
    notes.append("Rows are not removed until you apply this step.")
    return StepResult(
        frame=result,
        rows_affected=rows,
        cells_affected=rows * frame.shape[1],
        summary=summary,
        errors=(),
        errors_total=0,
        notes=tuple(notes),
        sample_before=sample_removed(frame, removed),
        sample_after=result.head(0),
    )


def cap_outliers(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    lower_percentile: float,
    upper_percentile: float,
) -> StepResult:
    """Clip selected numeric columns to the given percentiles."""
    chosen = require_columns(frame, columns)
    if not 0 <= lower_percentile < upper_percentile <= 100:
        raise CleaningError(
            "Percentile bounds must sit between 0 and 100, with the lower bound first."
        )
    for column in chosen:
        if not is_numeric_column(frame[column]):
            raise CleaningError(f"{column} is not numeric, so it cannot be capped.")
    result = frame.copy()
    notes: list[str] = []
    for column in chosen:
        series = frame[column]
        present = series.dropna()
        if present.empty:
            notes.append(f"{column} has no non-missing values, so it was left as it is.")
            continue
        lower = float(present.quantile(lower_percentile / 100))
        upper = float(present.quantile(upper_percentile / 100))
        result[column] = series.clip(lower=lower, upper=upper)
        notes.append(f"{column} is clipped to [{lower:.4g}, {upper:.4g}].")
    cells = count_cell_changes(frame, result, chosen)
    from modules.cleaning_common import values_differ

    mask = pd.Series(False, index=frame.index)
    for column in chosen:
        mask = mask | values_differ(frame[column], result[column])
    rows = int(mask.sum())
    summary = (
        f"Cap {', '.join(chosen)} at the {lower_percentile:g}th "
        f"and {upper_percentile:g}th percentiles. "
        f"{cells} cell(s) move to a bound. No row is deleted."
    )
    before, after = sample_edit(frame, result, chosen)
    return StepResult(
        frame=result,
        rows_affected=rows,
        cells_affected=cells,
        summary=summary,
        errors=(),
        errors_total=0,
        notes=tuple(notes),
        sample_before=before,
        sample_after=after,
    )
