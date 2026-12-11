"""Strip, case, and a reviewed category mapping."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.cleaning_common import CleaningError
from modules.text_cleaner import map_categories, transform_text, unique_text_values
from tests.conftest import unchanged


def test_strip_and_case_leave_missing_alone():
    frame = pd.DataFrame({"city": [" Colombo ", None, "KANDY"]})
    same = unchanged(frame)
    stripped = transform_text(frame, ["city"], "strip")
    same()
    assert stripped.frame.loc[0, "city"] == "Colombo"
    assert pd.isna(stripped.frame.loc[1, "city"])
    assert stripped.frame.loc[2, "city"] == "KANDY"
    lowered = transform_text(frame, ["city"], "lower")
    assert lowered.frame.loc[0, "city"] == " colombo "
    assert transform_text(frame, ["city"], "upper").frame.loc[2, "city"] == "KANDY"
    titled = transform_text(stripped.frame, ["city"], "title")
    assert titled.frame.loc[2, "city"] == "Kandy"


def test_mapping_replaces_only_reviewed_values():
    frame = pd.DataFrame({"city": ["Colombo", " colombo ", "Kandy", None]})
    same = unchanged(frame)
    result = map_categories(frame, ["city"], {" colombo ": "Colombo"})
    same()
    assert list(result.frame["city"].dropna()) == ["Colombo", "Colombo", "Kandy"]
    assert result.cells_affected == 1
    assert pd.isna(result.frame.loc[3, "city"])


def test_text_steps_reject_numbers_and_empty_maps():
    frame = pd.DataFrame({"age": [1, 2, 3]})
    with pytest.raises(CleaningError, match="not a text"):
        transform_text(frame, ["age"], "lower")
    text = pd.DataFrame({"city": ["A", "B"]})
    with pytest.raises(CleaningError, match="empty"):
        map_categories(text, ["city"], {})
    assert unique_text_values(text["city"]) == ("A", "B")


def test_tiny_and_empty_text_frames():
    tiny = pd.DataFrame({"city": [" Ada "]})
    assert transform_text(tiny, ["city"], "strip").frame.loc[0, "city"] == "Ada"
    empty = pd.DataFrame({"city": pd.Series(dtype="object")})
    result = transform_text(empty, ["city"], "lower")
    assert result.cells_affected == 0
    assert len(result.frame) == 0
