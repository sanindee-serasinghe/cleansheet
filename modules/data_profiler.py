"""Column profiles. Read-only: the input dataframe is not modified."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd


@dataclass(frozen=True)
class ColumnProfile:
    """Facts about one column. Numeric stats are empty for text columns."""

    name: str
    dtype: str
    non_null: int
    missing_count: int
    missing_pct: float
    unique_count: int
    duplicate_count: int
    is_numeric: bool
    minimum: float | None = None
    maximum: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    most_frequent: str | None = None
    most_frequent_count: int | None = None


def profile_dataframe(frame: pd.DataFrame) -> list[ColumnProfile]:
    """Profile every column. An empty frame with no columns returns ``[]``."""
    return [profile_column(frame, column) for column in frame.columns]


def profile_column(frame: pd.DataFrame, column: str) -> ColumnProfile:
    """Profile a single column using ``isna``, ``nunique``, and ``describe``."""
    series = frame[column]
    rows = len(frame)
    missing = int(series.isna().sum())
    present = series.dropna()
    non_null = int(present.shape[0])
    missing_pct = (missing / rows * 100.0) if rows else 0.0
    unique_count = int(present.nunique(dropna=True)) if non_null else 0
    # Extra copies only. The first time a value appears is not counted.
    duplicate_count = int(present.duplicated().sum()) if non_null else 0
    numeric = is_numeric_series(series)

    stats: dict[str, float | None] = {
        "minimum": None,
        "maximum": None,
        "mean": None,
        "median": None,
        "std": None,
    }
    most_frequent: str | None = None
    most_frequent_count: int | None = None

    if numeric and non_null:
        described = present.describe()
        stats["minimum"] = _as_float(described.get("min"))
        stats["maximum"] = _as_float(described.get("max"))
        stats["mean"] = _as_float(described.get("mean"))
        stats["median"] = _as_float(described.get("50%"))
        # Sample standard deviation needs two values. describe() returns NaN otherwise.
        stats["std"] = _as_float(described.get("std")) if non_null >= 2 else None
    elif non_null:
        counts = present.astype(str).value_counts()
        most_frequent = str(counts.index[0])
        most_frequent_count = int(counts.iloc[0])

    return ColumnProfile(
        name=str(column),
        dtype=str(series.dtype),
        non_null=non_null,
        missing_count=missing,
        missing_pct=missing_pct,
        unique_count=unique_count,
        duplicate_count=duplicate_count,
        is_numeric=numeric,
        most_frequent=most_frequent,
        most_frequent_count=most_frequent_count,
        **stats,
    )


def profiles_to_frame(profiles: list[ColumnProfile]) -> pd.DataFrame:
    """A table for the explorer. Rounding for display happens in the UI."""
    if not profiles:
        return pd.DataFrame(
            columns=[
                "name",
                "dtype",
                "non_null",
                "missing_count",
                "missing_pct",
                "unique_count",
                "duplicate_count",
                "minimum",
                "maximum",
                "mean",
                "median",
                "std",
                "most_frequent",
                "most_frequent_count",
            ]
        )
    rows = []
    for profile in profiles:
        row = asdict(profile)
        row.pop("is_numeric")
        rows.append(row)
    return pd.DataFrame(rows)


def preview_frame(frame: pd.DataFrame, rows: int = 20) -> pd.DataFrame:
    """The first ``rows`` of a copy, so a preview cannot alias the original."""
    return frame.head(rows).copy()


def is_numeric_series(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series):
        return False
    return bool(pd.api.types.is_numeric_dtype(series))


def _as_float(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)
