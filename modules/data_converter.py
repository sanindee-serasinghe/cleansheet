"""Type conversion that reports failures instead of hiding them.

``to_numeric`` and ``to_datetime`` are called with ``errors="coerce"``.
Coercion is not silent here: every value that becomes missing is listed, and
the step is only kept if the user applies it after reading that list.

Integer conversion uses pandas' nullable ``Int64``. A fractional number such
as ``1.5`` is a failure, not a truncated ``1``. Float conversion uses
``to_numeric``. Datetime conversion uses ``to_datetime``. Text conversion
uses the string dtype and does not fail on ordinary values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from modules.cleaning_common import (
    CleaningError,
    StepResult,
    count_cell_changes,
    require_columns,
    sample_edit,
)

_TARGETS = {"int", "float", "string", "datetime"}
_ERROR_CAP = 50


def convert_columns(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    target: str,
) -> StepResult:
    """Convert ``columns`` to ``target``. Failures become missing only in the result."""
    chosen = require_columns(frame, columns)
    if target not in _TARGETS:
        raise CleaningError("Choose int, float, string, or datetime.")
    result = frame.copy()
    errors: list[tuple[str, str, str]] = []
    for column in chosen:
        converted, column_errors = _convert_series(frame[column], column, target)
        result[column] = converted
        errors.extend(column_errors)
    cells = count_cell_changes(frame, result, chosen)
    from modules.cleaning_common import values_differ

    mask = pd.Series(False, index=frame.index)
    for column in chosen:
        mask = mask | values_differ(frame[column], result[column])
    rows = int(mask.sum())
    total = len(errors)
    if total == 0:
        summary = (
            f"Convert {', '.join(chosen)} to {target}. "
            f"{cells} cell(s) change and none become missing."
        )
    else:
        summary = (
            f"Convert {', '.join(chosen)} to {target}. "
            f"{total} value(s) cannot be converted and would become missing if you apply this."
        )
    before, after = sample_edit(frame, result, chosen)
    return StepResult(
        frame=result,
        rows_affected=rows,
        cells_affected=cells,
        summary=summary,
        errors=tuple(errors[:_ERROR_CAP]),
        errors_total=total,
        notes=_notes(target, total),
        sample_before=before,
        sample_after=after,
    )


def _convert_series(
    series: pd.Series,
    column: str,
    target: str,
) -> tuple[pd.Series, list[tuple[str, str, str]]]:
    if target == "string":
        return series.astype("string"), []
    if target == "float":
        return _to_float(series, column)
    if target == "int":
        return _to_int(series, column)
    return _to_datetime(series, column)


def _to_float(series: pd.Series, column: str) -> tuple[pd.Series, list[tuple[str, str, str]]]:
    numeric = pd.to_numeric(series, errors="coerce")
    bad = series.notna() & numeric.isna()
    return numeric.astype("float64"), _failures(series, bad, column)


def _to_int(series: pd.Series, column: str) -> tuple[pd.Series, list[tuple[str, str, str]]]:
    numeric = pd.to_numeric(series, errors="coerce")
    failed_parse = series.notna() & numeric.isna()
    rounded = numeric.round()
    fractional = numeric.notna() & (numeric - rounded).abs().gt(1e-9)
    finite = pd.Series(np.isfinite(pd.to_numeric(numeric, errors="coerce")), index=series.index)
    non_finite = numeric.notna() & ~finite.fillna(False)
    bad = failed_parse | fractional | non_finite
    good = numeric.notna() & ~bad
    converted = pd.Series(pd.NA, index=series.index, dtype="Int64")
    if bool(good.any()):
        converted.loc[good] = rounded.loc[good].astype("int64")
    errors = _failures(series, bad, column)
    return converted, errors


def _to_datetime(series: pd.Series, column: str) -> tuple[pd.Series, list[tuple[str, str, str]]]:
    try:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        parsed = pd.to_datetime(series, errors="coerce")
    bad = series.notna() & parsed.isna()
    return parsed, _failures(series, bad, column)


def _failures(series: pd.Series, bad: pd.Series, column: str) -> list[tuple[str, str, str]]:
    found: list[tuple[str, str, str]] = []
    for index in series.index[bad.fillna(False)]:
        found.append((str(index), column, str(series.loc[index])))
    return found


def _notes(target: str, errors: int) -> tuple[str, ...]:
    if target == "int":
        base = "Integers use the nullable Int64 dtype. 1.5 is rejected rather than truncated to 1."
    elif target == "datetime":
        base = "Dates that do not parse become missing. Confirm day-month order before applying."
    elif target == "float":
        base = (
            "Non-numeric text becomes missing. Currency marks such as 'USD' are not stripped here."
        )
    else:
        base = "Text conversion keeps missing cells as missing."
    if errors:
        return (
            base,
            "Applying this step writes those failures as missing. "
            "Cancel if that is not what you want.",
        )
    return (base,)
