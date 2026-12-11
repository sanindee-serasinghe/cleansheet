"""Flag outliers. Never drop or change rows.

Two univariate methods are supported.

* IQR (Tukey fences), default multiplier 1.5. The fences are built from the
  25th and 75th percentiles, so a few extreme points do not move them.
* Z-score, default threshold 3. This uses the sample mean and the sample
  standard deviation (``ddof=1``). Those two statistics include the extreme
  points, so one huge value can hide itself and its neighbours.

A column is skipped when it is not numeric, when it is constant, or when it
has fewer than ``MIN_NUMERIC_VALUES`` non-null numbers. Five is the handful
used here: below that, both a standard deviation and a quartile fence are
too noisy to trust.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

MIN_NUMERIC_VALUES = 5
DEFAULT_IQR_K = 1.5
DEFAULT_Z_THRESHOLD = 3.0
_MAX_INDEXES = 200


@dataclass(frozen=True)
class OutlierColumn:
    """Outliers flagged in one column. ``values`` lines up with ``row_indices``."""

    column: str
    method: str
    threshold: float
    lower: float
    upper: float
    count: int
    row_indices: tuple[Any, ...]
    values: tuple[float, ...]
    explanation: str


def suitable_numeric_columns(frame: pd.DataFrame) -> list[str]:
    """Numeric columns that have enough values and some variation."""
    return [str(column) for column in frame.columns if column_skip_reason(frame[column]) is None]


def column_skip_reason(series: pd.Series) -> str | None:
    """Why a column is not used, or ``None`` when it is suitable."""
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        return "not numeric"
    present = series.dropna()
    if len(present) < MIN_NUMERIC_VALUES:
        return f"fewer than {MIN_NUMERIC_VALUES} non-null values"
    if int(present.nunique()) < 2 or float(present.std(ddof=0)) == 0.0:
        return "constant column"
    return None


def full_outlier_mask(
    series: pd.Series,
    *,
    method: str = "iqr",
    threshold: float = DEFAULT_IQR_K,
) -> pd.Series:
    """Boolean mask aligned to ``series``. True means outlier.

    The mask is not capped. A skipped column (not numeric, constant, too
    small, or an IQR of 0) is all False. Missing values are False.
    """
    if method not in {"iqr", "zscore"}:
        raise ValueError("method must be 'iqr' or 'zscore'")
    if threshold <= 0:
        raise ValueError("threshold must be positive")
    empty = pd.Series(False, index=series.index)
    if column_skip_reason(series) is not None:
        return empty
    present = series.dropna().astype(float)
    if method == "iqr":
        q1 = float(present.quantile(0.25))
        q3 = float(present.quantile(0.75))
        iqr = q3 - q1
        if iqr == 0:
            return empty
        lower = q1 - threshold * iqr
        upper = q3 + threshold * iqr
    else:
        values = present.to_numpy(dtype=float)
        mean = float(np.mean(values))
        std = float(np.std(values, ddof=1))
        if std == 0:
            return empty
        lower = mean - threshold * std
        upper = mean + threshold * std
    return ((series < lower) | (series > upper)).fillna(False)


def detect_outliers(
    frame: pd.DataFrame,
    *,
    method: str = "iqr",
    threshold: float = DEFAULT_IQR_K,
) -> list[OutlierColumn]:
    """Flag outliers on suitable numeric columns.

    ``method`` is ``"iqr"`` or ``"zscore"``. ``threshold`` is the IQR
    multiplier or the absolute z-score cutoff. It must be positive.
    The dataframe is not modified.
    """
    if method not in {"iqr", "zscore"}:
        raise ValueError("method must be 'iqr' or 'zscore'")
    if threshold <= 0:
        raise ValueError("threshold must be positive")

    findings: list[OutlierColumn] = []
    for column in frame.columns:
        series = frame[column]
        if column_skip_reason(series) is not None:
            continue
        if method == "iqr":
            finding = _iqr(str(column), series, threshold)
        else:
            finding = _zscore(str(column), series, threshold)
        if finding is not None and finding.count:
            findings.append(finding)
    return findings


def _iqr(column: str, series: pd.Series, k: float) -> OutlierColumn | None:
    present = series.dropna().astype(float)
    q1 = float(present.quantile(0.25))
    q3 = float(present.quantile(0.75))
    iqr = q3 - q1
    # A zero IQR means the middle half is a single value. Fences would
    # collapse onto that value and flag most of the rest, which is noise.
    if iqr == 0:
        return None
    lower = q1 - k * iqr
    upper = q3 + k * iqr
    mask = (series < lower) | (series > upper)
    explanation = (
        f"IQR fences with k={k:.2f}: Q1={q1:.4g}, Q3={q3:.4g}, IQR={iqr:.4g}. "
        f"Values below {lower:.4g} or above {upper:.4g} are flagged. "
        "The fences come from the middle half of the data, so a few extreme "
        "points do not move them."
    )
    return _pack(column, "iqr", k, lower, upper, series, mask, explanation)


def _zscore(column: str, series: pd.Series, threshold: float) -> OutlierColumn | None:
    present = series.dropna().astype(float)
    values = present.to_numpy(dtype=float)
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1))
    if std == 0:
        return None
    lower = mean - threshold * std
    upper = mean + threshold * std
    z = (series.astype(float) - mean) / std
    mask = series.notna() & (z.abs() > threshold)
    explanation = (
        f"Sample z-score with threshold {threshold:.2f}: mean={mean:.4g}, "
        f"standard deviation={std:.4g} (ddof=1). "
        f"Values below {lower:.4g} or above {upper:.4g} have |z| greater than "
        f"{threshold:.2f}. The mean and standard deviation include the extreme "
        "values, which can hide an outlier or the points next to it."
    )
    return _pack(column, "zscore", threshold, lower, upper, series, mask, explanation)


def _pack(
    column: str,
    method: str,
    threshold: float,
    lower: float,
    upper: float,
    series: pd.Series,
    mask: pd.Series,
    explanation: str,
) -> OutlierColumn:
    flagged = series.loc[mask.fillna(False)]
    return OutlierColumn(
        column=column,
        method=method,
        threshold=float(threshold),
        lower=float(lower),
        upper=float(upper),
        count=int(flagged.shape[0]),
        row_indices=tuple(flagged.index.tolist()[:_MAX_INDEXES]),
        values=tuple(float(value) for value in flagged.tolist()[:_MAX_INDEXES]),
        explanation=explanation,
    )
