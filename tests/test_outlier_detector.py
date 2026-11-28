"""IQR and z-score flags. Rows are never removed."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.outlier_detector import (
    MIN_NUMERIC_VALUES,
    column_skip_reason,
    detect_outliers,
    suitable_numeric_columns,
)
from tests.conftest import unchanged


def test_iqr_flags_a_clear_outlier():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]})
    same = unchanged(frame)
    found = detect_outliers(frame, method="iqr", threshold=1.5)
    same()
    assert len(frame) == 10
    assert found[0].count == 1
    assert found[0].values == (100.0,)
    assert "IQR" in found[0].explanation
    assert found[0].method == "iqr"


def test_zscore_flags_a_clear_outlier_and_threshold_is_configurable():
    values = [10] * 20 + [200]
    frame = pd.DataFrame({"value": values})
    same = unchanged(frame)
    loose = detect_outliers(frame, method="zscore", threshold=3)
    tight = detect_outliers(frame, method="zscore", threshold=5)
    same()
    assert loose[0].values == (200.0,)
    assert loose[0].method == "zscore"
    assert "z-score" in loose[0].explanation
    assert tight == []


def test_larger_iqr_k_flags_fewer_or_equal_points():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 40]})
    low = detect_outliers(frame, method="iqr", threshold=0.5)
    high = detect_outliers(frame, method="iqr", threshold=3)
    low_count = low[0].count if low else 0
    high_count = high[0].count if high else 0
    assert low_count >= high_count


def test_constant_column_is_skipped():
    frame = pd.DataFrame({"flat": [5, 5, 5, 5, 5, 5], "value": [1, 2, 3, 4, 5, 100]})
    assert column_skip_reason(frame["flat"]) == "constant column"
    found = detect_outliers(frame, method="iqr")
    assert [item.column for item in found] == ["value"]


def test_tiny_column_is_skipped():
    frame = pd.DataFrame({"value": [1, 2, 100]})
    assert len(frame) < MIN_NUMERIC_VALUES
    assert "fewer than" in column_skip_reason(frame["value"])
    assert detect_outliers(frame) == []


def test_no_numeric_columns():
    frame = pd.DataFrame({"city": ["A", "B", "C", "D", "E", "F"]})
    assert suitable_numeric_columns(frame) == []
    assert detect_outliers(frame, method="iqr") == []
    assert detect_outliers(frame, method="zscore") == []


def test_empty_frame():
    assert detect_outliers(pd.DataFrame()) == []
    assert detect_outliers(pd.DataFrame(columns=["a"])) == []


def test_all_empty_numeric_column():
    frame = pd.DataFrame({"value": [None, None, None, None, None, None]})
    assert detect_outliers(frame) == []


def test_boolean_column_is_not_numeric_for_outliers():
    frame = pd.DataFrame({"flag": [True, False, True, False, True, False]})
    assert column_skip_reason(frame["flag"]) == "not numeric"
    assert detect_outliers(frame) == []


def test_invalid_method_and_threshold():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6]})
    with pytest.raises(ValueError, match="method"):
        detect_outliers(frame, method="mad")
    with pytest.raises(ValueError, match="positive"):
        detect_outliers(frame, method="iqr", threshold=0)


def test_does_not_remove_rows():
    frame = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]})
    before = frame.copy()
    detect_outliers(frame, method="iqr")
    detect_outliers(frame, method="zscore", threshold=1)
    pd.testing.assert_frame_equal(frame, before)
