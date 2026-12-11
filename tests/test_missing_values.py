"""Imputation and dropping missing values. The input is never edited."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.cleaning_common import CleaningError
from modules.missing_values import fill_missing
from tests.conftest import unchanged


def test_drop_rows_with_missing_in_selected_columns():
    frame = pd.DataFrame({"age": [1, None, 3], "city": ["A", "B", None]})
    same = unchanged(frame)
    result = fill_missing(frame, ["age"], "drop")
    same()
    assert result.rows_affected == 1
    assert list(result.frame["age"]) == [1, 3]
    assert list(result.frame["city"].iloc[:1]) == ["A"]
    assert pd.isna(result.frame["city"].iloc[1])


def test_mean_median_mode_and_custom():
    frame = pd.DataFrame({"age": [1.0, 3.0, None], "city": ["A", "A", None]})
    mean = fill_missing(frame, ["age"], "mean")
    assert mean.frame.loc[2, "age"] == 2
    assert mean.cells_affected == 1
    median = fill_missing(frame, ["age"], "median")
    assert median.frame.loc[2, "age"] == 2
    mode = fill_missing(frame, ["city"], "mode")
    assert mode.frame.loc[2, "city"] == "A"
    custom = fill_missing(frame, ["city"], "custom", "Unknown")
    assert custom.frame.loc[2, "city"] == "Unknown"
    numeric = fill_missing(frame, ["age"], "custom", "0")
    assert numeric.frame.loc[2, "age"] == 0


def test_mode_tie_uses_the_sorted_first_value():
    frame = pd.DataFrame({"city": ["B", "A", None]})
    result = fill_missing(frame, ["city"], "mode")
    assert result.frame.loc[2, "city"] == "A"


def test_mean_rejects_text_and_all_empty_column():
    text = pd.DataFrame({"city": ["A", None]})
    with pytest.raises(CleaningError, match="not numeric"):
        fill_missing(text, ["city"], "mean")
    empty = pd.DataFrame({"age": [None, None, None]})
    with pytest.raises(CleaningError, match="undefined"):
        fill_missing(empty, ["age"], "median")
    with pytest.raises(CleaningError, match="undefined"):
        fill_missing(empty, ["age"], "mode")


def test_custom_number_required_for_numeric_columns():
    frame = pd.DataFrame({"age": [1.0, None]})
    with pytest.raises(CleaningError, match="not a number"):
        fill_missing(frame, ["age"], "custom", "Unknown")


def test_no_missing_values_changes_nothing():
    frame = pd.DataFrame({"age": [1.0, 2.0, 3.0]})
    same = unchanged(frame)
    result = fill_missing(frame, ["age"], "mean")
    same()
    assert result.cells_affected == 0
    assert result.rows_affected == 0
    pd.testing.assert_series_equal(result.frame["age"], frame["age"])


def test_empty_frame_and_empty_selection():
    empty = pd.DataFrame({"age": pd.Series(dtype="float64")})
    dropped = fill_missing(empty, ["age"], "drop")
    assert dropped.rows_affected == 0
    assert len(dropped.frame) == 0
    with pytest.raises(CleaningError, match="at least one"):
        fill_missing(empty, [], "drop")
    with pytest.raises(CleaningError, match="Unknown"):
        fill_missing(pd.DataFrame({"age": [1.0]}), ["missing"], "mean")
