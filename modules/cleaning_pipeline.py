"""Replay cleaning steps from the original table.

The session stores an ordered list of operation specs. The working copy is
always ``replay(original, specs)``. Undo drops the last spec and replays.
Reset replays an empty list, which is a copy of the original. The original
frame passed in is not modified.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

import pandas as pd

from modules.cleaning_common import CleaningError, OperationSpec, StepResult
from modules.data_converter import convert_columns
from modules.duplicate_handler import drop_duplicate_rows
from modules.missing_values import fill_missing
from modules.outlier_treatment import cap_outliers, remove_outlier_rows
from modules.text_cleaner import map_categories, transform_text


@dataclass(frozen=True)
class AppliedOperation:
    """One step that was applied, with the counts and the time it was applied."""

    spec: OperationSpec
    name: str
    columns: tuple[str, ...]
    method: str
    parameters: tuple[tuple[str, str], ...]
    rows_affected: int
    cells_affected: int
    timestamp: str
    summary: str

    def as_dict(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "operation": self.name,
            "columns": list(self.columns),
            "method": self.method,
            "parameters": dict(self.parameters),
            "rows_affected": self.rows_affected,
            "cells_affected": self.cells_affected,
            "summary": self.summary,
        }


def make_spec(
    kind: str,
    columns: tuple[str, ...] | list[str],
    method: str,
    **parameters: str,
) -> OperationSpec:
    """Build a spec. Parameter values are stored as strings, sorted by key."""
    items = tuple(sorted((str(key), str(value)) for key, value in parameters.items()))
    return OperationSpec(
        kind=kind,
        columns=tuple(str(column) for column in columns),
        method=method,
        parameters=items,
    )


def operation_name(spec: OperationSpec) -> str:
    """A short label for the audit log."""
    names = {
        ("missing", "drop"): "Drop rows with missing values",
        ("missing", "mean"): "Fill missing with mean",
        ("missing", "median"): "Fill missing with median",
        ("missing", "mode"): "Fill missing with mode",
        ("missing", "custom"): "Fill missing with a custom value",
        ("duplicates", "full"): "Remove fully duplicated rows",
        ("duplicates", "subset"): "Remove duplicates on selected columns",
        ("text", "strip"): "Strip spaces",
        ("text", "lower"): "Lowercase text",
        ("text", "upper"): "Uppercase text",
        ("text", "title"): "Title-case text",
        ("text", "map"): "Standardise categories",
        ("convert", "int"): "Convert to integer",
        ("convert", "float"): "Convert to float",
        ("convert", "string"): "Convert to text",
        ("convert", "datetime"): "Convert to datetime",
        ("outliers", "remove"): "Remove outlier rows",
        ("outliers", "cap"): "Cap values at percentiles",
    }
    return names.get((spec.kind, spec.method), f"{spec.kind}: {spec.method}")


def apply_operation(frame: pd.DataFrame, spec: OperationSpec) -> StepResult:
    """Run one spec. ``frame`` is not modified."""
    kind = spec.kind
    columns = spec.columns
    if kind == "missing":
        custom = spec.param("custom") or None
        return fill_missing(frame, columns, spec.method, custom)
    if kind == "duplicates":
        if spec.method == "full":
            return drop_duplicate_rows(frame, None)
        return drop_duplicate_rows(frame, columns)
    if kind == "text" and spec.method == "map":
        raw = spec.param("mapping", "{}")
        try:
            mapping = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CleaningError("The category mapping is not valid JSON.") from exc
        if not isinstance(mapping, dict):
            raise CleaningError("The category mapping must be a set of replacements.")
        cleaned = {str(key): str(value) for key, value in mapping.items()}
        return map_categories(frame, columns, cleaned)
    if kind == "text":
        return transform_text(frame, columns, spec.method)
    if kind == "convert":
        return convert_columns(frame, columns, spec.method)
    if kind == "outliers" and spec.method == "remove":
        return remove_outlier_rows(frame, columns, spec.param("rule", "iqr"))
    if kind == "outliers" and spec.method == "cap":
        return cap_outliers(
            frame,
            columns,
            _as_float(spec.param("lower", "5"), "lower percentile"),
            _as_float(spec.param("upper", "95"), "upper percentile"),
        )
    raise CleaningError(f"Unknown cleaning step: {kind} / {spec.method}.")


def replay(
    original: pd.DataFrame,
    specs: tuple[OperationSpec, ...] | list[OperationSpec],
) -> pd.DataFrame:
    """Apply ``specs`` in order to a copy of ``original``."""
    current = original.copy(deep=True)
    for spec in specs:
        current = apply_operation(current, spec).frame
    return current


def commit_operation(
    frame: pd.DataFrame,
    spec: OperationSpec,
    *,
    when: datetime | None = None,
) -> tuple[pd.DataFrame, AppliedOperation]:
    """Apply ``spec`` and return the new frame plus the audit record."""
    result = apply_operation(frame, spec)
    stamp = (when or datetime.now(UTC)).isoformat(timespec="seconds")
    record = AppliedOperation(
        spec=spec,
        name=operation_name(spec),
        columns=spec.columns,
        method=spec.method,
        parameters=spec.parameters,
        rows_affected=result.rows_affected,
        cells_affected=result.cells_affected,
        timestamp=stamp,
        summary=result.summary,
    )
    return result.frame, record


def _as_float(value: str, label: str) -> float:
    try:
        return float(value)
    except ValueError as exc:
        raise CleaningError(f"The {label} must be a number.") from exc
