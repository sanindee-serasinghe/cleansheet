"""Shared types for cleaning steps. No Streamlit imports.

Every step returns a new dataframe. Callers keep the original upload and
replay these steps onto a copy.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


class CleaningError(Exception):
    """A problem the user can fix by changing the step. Safe to show in the UI."""


@dataclass(frozen=True)
class OperationSpec:
    """One reversible step. Parameters are strings so the log can be exported."""

    kind: str
    columns: tuple[str, ...]
    method: str
    parameters: tuple[tuple[str, str], ...] = ()

    def param(self, key: str, default: str = "") -> str:
        for name, value in self.parameters:
            if name == key:
                return value
        return default


@dataclass(frozen=True)
class StepResult:
    """What a step would do, plus the frame it produces. The input is unchanged."""

    frame: pd.DataFrame
    rows_affected: int
    cells_affected: int
    summary: str
    errors: tuple[tuple[str, str, str], ...]
    errors_total: int
    notes: tuple[str, ...]
    sample_before: pd.DataFrame
    sample_after: pd.DataFrame


def require_columns(frame: pd.DataFrame, columns: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Return the column names, or raise if the selection is empty or unknown."""
    chosen = tuple(str(column) for column in columns)
    if not chosen:
        raise CleaningError("Select at least one column.")
    missing = [column for column in chosen if column not in frame.columns]
    if missing:
        joined = ", ".join(missing)
        raise CleaningError(f"Unknown columns: {joined}.")
    return chosen


def values_differ(before: pd.Series, after: pd.Series) -> pd.Series:
    """True where the two series differ. Missing compared with missing is not a change."""
    left = before.astype("string").fillna("\0NA")
    right = after.astype("string").fillna("\0NA")
    return left != right


def count_cell_changes(before: pd.DataFrame, after: pd.DataFrame, columns: tuple[str, ...]) -> int:
    """Cells whose displayed value changed. Rows that were removed are not counted here."""
    total = 0
    for column in columns:
        if column not in before.columns or column not in after.columns:
            continue
        aligned = after[column].reindex(before.index)
        total += int(values_differ(before[column], aligned).sum())
    return total


def sample_edit(
    before: pd.DataFrame,
    after: pd.DataFrame,
    columns: tuple[str, ...],
    limit: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Up to ``limit`` rows that changed, for the before/after preview."""
    shown = [column for column in columns if column in before.columns]
    if not shown:
        empty = before.head(0)
        return empty, empty
    changed_index: list[object] = []
    for index in before.index:
        if index not in after.index:
            continue
        for column in shown:
            if bool(values_differ(before.loc[[index], column], after.loc[[index], column]).iloc[0]):
                changed_index.append(index)
                break
        if len(changed_index) >= limit:
            break
    if not changed_index:
        empty = before.loc[:, shown].head(0)
        return empty, empty
    return before.loc[changed_index, shown], after.loc[changed_index, shown]


def sample_removed(before: pd.DataFrame, removed_index: pd.Index, limit: int = 5) -> pd.DataFrame:
    """Rows that a drop step would take out."""
    if len(removed_index) == 0:
        return before.head(0)
    return before.loc[removed_index].head(limit)


def is_text_series(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return False
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    return bool(pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series))


def is_numeric_column(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series):
        return False
    return bool(pd.api.types.is_numeric_dtype(series))
