"""Remove duplicate rows. The input frame is not modified.

``keep="first"`` matches the phase 3 count of extra copies: the earliest row
for each key stays, and the later copies are the ones removed. Nothing is
removed until this step is applied.
"""

from __future__ import annotations

import pandas as pd

from modules.cleaning_common import StepResult, require_columns, sample_removed


def drop_duplicate_rows(
    frame: pd.DataFrame,
    columns: tuple[str, ...] | list[str] | None = None,
) -> StepResult:
    """Drop extra copies of a row.

    ``columns is None`` means the whole row. A list of columns identifies a
    duplicate by that subset only. An empty list is an error, not "all columns".
    """
    if columns is None:
        subset: list[str] | None = None
        label = "the whole row"
        chosen: tuple[str, ...] = tuple(str(column) for column in frame.columns)
    else:
        chosen = require_columns(frame, columns)
        subset = list(chosen)
        label = ", ".join(chosen)

    if len(frame) == 0:
        return StepResult(
            frame=frame.copy(),
            rows_affected=0,
            cells_affected=0,
            summary="The table has no rows, so there is nothing to de-duplicate.",
            errors=(),
            errors_total=0,
            notes=(),
            sample_before=frame.head(0),
            sample_after=frame.head(0),
        )

    extra = frame.duplicated(subset=subset, keep="first")
    removed = frame.index[extra]
    result = frame.loc[~extra].copy()
    rows = int(extra.sum())
    cells = rows * frame.shape[1]
    if rows == 0:
        summary = f"No extra copies were found on {label}."
    else:
        summary = (
            f"Remove {rows} extra row(s) that repeat {label}. The first row for each key stays."
        )
    return StepResult(
        frame=result,
        rows_affected=rows,
        cells_affected=cells,
        summary=summary,
        errors=(),
        errors_total=0,
        notes=("This uses keep='first'. Later copies are the ones you see in the preview.",),
        sample_before=sample_removed(frame, removed),
        sample_after=result.head(0),
    )
