"""Type conversion lists the values that would become missing."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.cleaning_common import CleaningError
from modules.data_converter import convert_columns
from tests.conftest import unchanged


def test_float_and_int_report_failures_and_do_not_truncate():
    frame = pd.DataFrame({"value": ["1", "1.5", "five", None]})
    same = unchanged(frame)
    floats = convert_columns(frame, ["value"], "float")
    same()
    assert floats.errors_total == 1
    assert floats.errors[0][2] == "five"
    assert pd.isna(floats.frame.loc[2, "value"])
    assert floats.frame.loc[1, "value"] == 1.5
    integers = convert_columns(frame, ["value"], "int")
    assert integers.frame["value"].dtype.name == "Int64"
    assert integers.frame.loc[0, "value"] == 1
    failed = {item[2] for item in integers.errors}
    assert failed == {"1.5", "five"}
    assert pd.isna(integers.frame.loc[1, "value"])


def test_datetime_reports_bad_values():
    frame = pd.DataFrame({"registered": ["2024-01-15", "not-a-date", None]})
    result = convert_columns(frame, ["registered"], "datetime")
    assert result.errors_total == 1
    assert result.errors[0][2] == "not-a-date"
    assert pd.isna(result.frame.loc[1, "registered"])
    assert pd.notna(result.frame.loc[0, "registered"])


def test_string_conversion_keeps_missing():
    frame = pd.DataFrame({"age": [1, None]})
    result = convert_columns(frame, ["age"], "string")
    assert result.errors_total == 0
    assert pd.isna(result.frame.loc[1, "age"])
    assert result.frame.loc[0, "age"] == "1" or result.frame.loc[0, "age"] == "1.0"


def test_invalid_target_and_empty_frame():
    frame = pd.DataFrame({"age": [1]})
    with pytest.raises(CleaningError, match="Choose"):
        convert_columns(frame, ["age"], "bool")
    empty = pd.DataFrame({"age": pd.Series(dtype="object")})
    result = convert_columns(empty, ["age"], "float")
    assert result.errors_total == 0
    assert len(result.frame) == 0
