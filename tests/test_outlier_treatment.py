"""Removing and capping outliers. Rows stay until the step is applied."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.cleaning_common import CleaningError
from modules.outlier_treatment import cap_outliers, remove_outlier_rows
from tests.conftest import unchanged


def test_iqr_removal_drops_only_flagged_rows():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]})
    same = unchanged(frame)
    result = remove_outlier_rows(frame, ["value"], "iqr")
    same()
    assert result.rows_affected == 1
    assert 100 not in set(result.frame["value"])
    assert len(result.frame) == 9
    assert list(result.sample_before["value"]) == [100]


def test_zscore_removal_uses_the_default_threshold():
    frame = pd.DataFrame({"value": [10] * 20 + [200]})
    result = remove_outlier_rows(frame, ["value"], "zscore")
    assert list(result.frame["value"]) == [10] * 20
    assert result.rows_affected == 1


def test_cap_pulls_values_to_percentile_bounds():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]})
    same = unchanged(frame)
    result = cap_outliers(frame, ["value"], 10, 90)
    same()
    assert len(result.frame) == len(frame)
    assert result.frame["value"].max() < 100
    assert result.cells_affected >= 1
    assert "No row is deleted" in result.summary


def test_unsuitable_columns_and_invalid_bounds():
    tiny = pd.DataFrame({"value": [1, 2, 100]})
    with pytest.raises(CleaningError, match="fewer than 5"):
        remove_outlier_rows(tiny, ["value"], "iqr")
    text = pd.DataFrame({"city": ["A", "B", "C", "D", "E", "F"]})
    with pytest.raises(CleaningError, match="not numeric"):
        cap_outliers(text, ["city"], 5, 95)
    numeric = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6]})
    with pytest.raises(CleaningError, match="Percentile"):
        cap_outliers(numeric, ["value"], 90, 10)
    empty = pd.DataFrame({"value": pd.Series(dtype="float64")})
    with pytest.raises(CleaningError):
        remove_outlier_rows(empty, ["value"], "iqr")


def test_no_numeric_columns_cannot_remove_outliers():
    frame = pd.DataFrame({"city": ["A"] * 6})
    with pytest.raises(CleaningError, match=r"not numeric|cannot be checked"):
        remove_outlier_rows(frame, ["city"], "zscore")
