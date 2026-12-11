"""Fill or drop missing values. The input frame is not modified.

Dropping rows is appropriate when a row is unusable without those fields and
you can afford to lose it. Do not drop when the fact that a value is missing
is itself information.

Mean fill suits a numeric column that is roughly symmetric and not dominated
by outliers. The mean is pulled toward extreme values, and the column becomes
float because a mean is often not a whole number.

Median fill suits a numeric column that is skewed or has outliers. The median
stays at the middle value, so one huge number does not set the fill.

Mode fill suits categories, and numeric codes where the most common label is
a fair stand-in. If several values tie, pandas returns them in sorted order
and this step uses the first, so a tie becomes the alphabetically first label
or the smallest number.

A custom value is for a sentinel you choose, such as ``Unknown`` or ``0``,
when the domain gives missing a meaning. A numeric column only accepts a
custom value that parses as a number.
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

_METHODS = {"drop", "mean", "median", "mode", "custom"}


def fill_missing(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    method: str,
    custom: str | None = None,
) -> StepResult:
    """Drop or fill missing cells in ``columns``. Returns a new frame."""
    chosen = require_columns(frame, columns)
    if method not in _METHODS:
        raise CleaningError("Choose drop, mean, median, mode, or a custom value.")
    if method == "drop":
        return _drop_rows(frame, chosen)
    return _fill(frame, chosen, method, custom)


def _drop_rows(frame: pd.DataFrame, columns: tuple[str, ...]) -> StepResult:
    missing = frame[list(columns)].isna().any(axis=1)
    removed = frame.index[missing]
    result = frame.loc[~missing].copy()
    rows = int(missing.sum())
    cells = rows * frame.shape[1]
    summary = (
        f"Drop {rows} row(s) that are missing a value in {', '.join(columns)}. "
        "A row is dropped when any selected column is missing, not only when all of them are."
        if rows
        else "No selected cell is missing, so no row would be dropped."
    )
    return StepResult(
        frame=result,
        rows_affected=rows,
        cells_affected=cells,
        summary=summary,
        errors=(),
        errors_total=0,
        notes=(
            "The first copy of a duplicated row is unrelated. "
            "This step only looks at missing cells.",
        ),
        sample_before=sample_removed(frame, removed),
        sample_after=result.head(0),
    )


def _fill(
    frame: pd.DataFrame,
    columns: tuple[str, ...],
    method: str,
    custom: str | None,
) -> StepResult:
    result = frame.copy()
    notes: list[str] = []
    for column in columns:
        series = frame[column]
        if method in {"mean", "median", "mode"} and series.dropna().empty:
            label = "mode" if method == "mode" else method
            raise CleaningError(f"{column} has no non-missing values, so the {label} is undefined.")
        if method in {"mean", "median"} and not is_numeric_column(series):
            raise CleaningError(
                f"{column} is not numeric, so a {method} fill does not apply. "
                "Use mode or a custom value for text."
            )
        fill_value = _fill_value(series, column, method, custom)
        result[column] = series.fillna(fill_value)
        if method in {"mean", "median"} and pd.api.types.is_integer_dtype(series):
            notes.append(
                f"{column} is stored as float after a {method} fill, "
                "because the fill may not be a whole number."
            )
    cells = count_cell_changes(frame, result, columns)
    rows = _rows_touched(frame, result, columns)
    if cells == 0:
        summary = "No missing values in the selected columns, so the fill changes nothing."
    else:
        summary = f"Fill {cells} missing cell(s) in {', '.join(columns)} with the {method} value."
    before, after = sample_edit(frame, result, columns)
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


def _fill_value(series: pd.Series, column: str, method: str, custom: str | None) -> object:
    present = series.dropna()
    if method == "mean":
        if present.empty:
            raise CleaningError(f"{column} has no non-missing values, so the mean is undefined.")
        return float(present.mean())
    if method == "median":
        if present.empty:
            raise CleaningError(f"{column} has no non-missing values, so the median is undefined.")
        return float(present.median())
    if method == "mode":
        if present.empty:
            raise CleaningError(f"{column} has no non-missing values, so there is no mode.")
        modes = present.mode(dropna=True)
        return modes.iloc[0]
    if custom is None or str(custom) == "":
        raise CleaningError("Enter the custom value to fill with.")
    if is_numeric_column(series):
        try:
            return float(str(custom).strip())
        except ValueError as exc:
            raise CleaningError(
                f"{column} is numeric. {custom!r} is not a number, so it was not used as a fill."
            ) from exc
    return str(custom)


def _rows_touched(before: pd.DataFrame, after: pd.DataFrame, columns: tuple[str, ...]) -> int:
    from modules.cleaning_common import values_differ

    mask = pd.Series(False, index=before.index)
    for column in columns:
        mask = mask | values_differ(before[column], after[column])
    return int(mask.sum())
