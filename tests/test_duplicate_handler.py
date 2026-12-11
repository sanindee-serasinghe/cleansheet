"""Duplicate removal, including a column subset."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.cleaning_common import CleaningError
from modules.duplicate_handler import drop_duplicate_rows
from tests.conftest import unchanged


def test_full_row_duplicates_keep_the_first():
    frame = pd.DataFrame({"name": ["Ada", "Ada", "Bea"], "city": ["A", "A", "B"]})
    same = unchanged(frame)
    result = drop_duplicate_rows(frame, None)
    same()
    assert result.rows_affected == 1
    assert len(result.frame) == 2
    assert list(result.frame["name"]) == ["Ada", "Bea"]
    assert list(result.sample_before["name"]) == ["Ada"]


def test_subset_duplicates_do_not_require_the_whole_row():
    frame = pd.DataFrame({"id": [1, 1, 2], "city": ["A", "B", "C"]})
    same = unchanged(frame)
    result = drop_duplicate_rows(frame, ["id"])
    same()
    assert result.rows_affected == 1
    assert list(result.frame["city"]) == ["A", "C"]
    assert drop_duplicate_rows(frame, None).rows_affected == 0


def test_no_duplicates_and_empty_frame():
    frame = pd.DataFrame({"a": [1, 2, 3]})
    assert drop_duplicate_rows(frame, None).rows_affected == 0
    empty = pd.DataFrame(columns=["a", "b"])
    assert drop_duplicate_rows(empty, None).rows_affected == 0
    assert len(drop_duplicate_rows(empty, ["a"]).frame) == 0


def test_empty_subset_is_rejected():
    frame = pd.DataFrame({"a": [1, 1]})
    with pytest.raises(CleaningError, match="at least one"):
        drop_duplicate_rows(frame, [])
