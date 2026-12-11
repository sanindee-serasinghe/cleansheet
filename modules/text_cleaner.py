"""Text steps. Missing cells stay missing. The input frame is not modified.

Strip removes leading and trailing spaces only. It does not change case.
Lower, upper, and title case use pandas string methods. Title case is a
simple capitalisation of each word, which is wrong for some names, so read
the preview.

A mapping is applied only to values you list. Anything you leave unchanged
stays as stored. The mapping is matched on the string form of the cell.
"""

from __future__ import annotations

import pandas as pd

from modules.cleaning_common import (
    CleaningError,
    StepResult,
    count_cell_changes,
    is_text_series,
    require_columns,
    sample_edit,
)

_CASE_METHODS = {
    "strip": "strip spaces",
    "lower": "lowercase",
    "upper": "uppercase",
    "title": "title case",
}


def transform_text(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    method: str,
) -> StepResult:
    """Strip or change case on text columns."""
    chosen = require_columns(frame, columns)
    if method not in _CASE_METHODS:
        raise CleaningError("Choose strip, lower, upper, or title.")
    _require_text(frame, chosen)
    result = frame.copy()
    for column in chosen:
        result[column] = _apply_case(frame[column], method)
    return _pack(frame, result, chosen, f"Apply {_CASE_METHODS[method]} to {', '.join(chosen)}.")


def map_categories(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str],
    mapping: dict[str, str],
) -> StepResult:
    """Replace values using a reviewed mapping. Keys are the current string form."""
    chosen = require_columns(frame, columns)
    _require_text(frame, chosen)
    if not mapping:
        raise CleaningError(
            "The mapping is empty. Change at least one replacement before applying."
        )
    result = frame.copy()
    for column in chosen:
        result[column] = _apply_mapping(frame[column], mapping)
    changed = {key: value for key, value in mapping.items() if key != value}
    summary = (
        f"Standardise {', '.join(chosen)} with {len(changed)} replacement(s)."
        if changed
        else "Every mapped value is identical to the current value, so nothing changes."
    )
    return _pack(frame, result, chosen, summary)


def unique_text_values(series: pd.Series, limit: int = 80) -> tuple[str, ...]:
    """Sorted unique non-missing strings, capped so the mapping table stays usable."""
    present = series.dropna()
    values = sorted({str(value) for value in present.tolist()})
    return tuple(values[:limit])


def _require_text(frame: pd.DataFrame, columns: tuple[str, ...]) -> None:
    rejected = [column for column in columns if not is_text_series(frame[column])]
    if rejected:
        joined = ", ".join(rejected)
        raise CleaningError(
            f"{joined} is not a text column. Text steps do not convert numbers or dates."
        )


def _apply_case(series: pd.Series, method: str) -> pd.Series:
    text = series.astype("string")
    if method == "strip":
        return text.str.strip()
    if method == "lower":
        return text.str.lower()
    if method == "upper":
        return text.str.upper()
    return text.str.title()


def _apply_mapping(series: pd.Series, mapping: dict[str, str]) -> pd.Series:
    def replace(value: object) -> object:
        if pd.isna(value):
            return value
        key = str(value)
        if key in mapping:
            return mapping[key]
        return value

    return series.map(replace)


def _pack(
    before: pd.DataFrame,
    after: pd.DataFrame,
    columns: tuple[str, ...],
    summary: str,
) -> StepResult:
    cells = count_cell_changes(before, after, columns)
    from modules.cleaning_common import values_differ

    mask = pd.Series(False, index=before.index)
    for column in columns:
        mask = mask | values_differ(before[column], after[column])
    rows = int(mask.sum())
    if cells == 0:
        summary = summary + " No cell changes."
    else:
        summary = f"{summary} {cells} cell(s) in {rows} row(s) change."
    sample_before, sample_after = sample_edit(before, after, columns)
    return StepResult(
        frame=after,
        rows_affected=rows,
        cells_affected=cells,
        summary=summary,
        errors=(),
        errors_total=0,
        notes=("Missing cells are left missing. They are not turned into the word 'nan'.",),
        sample_before=sample_before,
        sample_after=sample_after,
    )
