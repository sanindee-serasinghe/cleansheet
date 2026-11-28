"""Column profiles, including empty and tiny frames."""

from __future__ import annotations

import pandas as pd

from modules.data_profiler import preview_frame, profile_dataframe
from tests.conftest import unchanged


def test_numeric_and_categorical_profile():
    frame = pd.DataFrame(
        {
            "age": [10, 20, 30, None],
            "city": ["Colombo", "Kandy", "Colombo", "Kandy"],
        }
    )
    same = unchanged(frame)
    profiles = {item.name: item for item in profile_dataframe(frame)}
    same()

    age = profiles["age"]
    assert age.is_numeric
    assert age.missing_count == 1
    assert age.missing_pct == 25.0
    assert age.non_null == 3
    assert age.unique_count == 3
    assert age.minimum == 10
    assert age.maximum == 30
    assert age.median == 20
    assert age.mean == 20
    assert age.std is not None
    assert age.most_frequent is None

    city = profiles["city"]
    assert not city.is_numeric
    assert city.missing_count == 0
    assert city.unique_count == 2
    assert city.duplicate_count == 2
    assert city.most_frequent in {"Colombo", "Kandy"}
    assert city.most_frequent_count == 2
    assert city.mean is None


def test_no_missing_values():
    frame = pd.DataFrame({"a": [1, 2, 3, 4]})
    profile = profile_dataframe(frame)[0]
    assert profile.missing_count == 0
    assert profile.missing_pct == 0


def test_all_empty_column():
    frame = pd.DataFrame({"notes": [None, None, None]})
    profile = profile_dataframe(frame)[0]
    assert profile.non_null == 0
    assert profile.missing_count == 3
    assert profile.missing_pct == 100
    assert profile.unique_count == 0
    assert profile.most_frequent is None
    assert profile.mean is None


def test_empty_dataframe():
    assert profile_dataframe(pd.DataFrame()) == []
    profiles = profile_dataframe(pd.DataFrame(columns=["a", "b"]))
    assert len(profiles) == 2
    assert profiles[0].non_null == 0
    assert profiles[0].missing_pct == 0


def test_no_numeric_columns():
    frame = pd.DataFrame({"city": ["A", "B"], "name": ["Ada", "Bea"]})
    profiles = profile_dataframe(frame)
    assert all(not item.is_numeric for item in profiles)
    assert all(item.minimum is None for item in profiles)


def test_tiny_dataset_has_no_std():
    frame = pd.DataFrame({"x": [5], "label": ["only"]})
    profile = profile_dataframe(frame)[0]
    assert profile.mean == 5
    assert profile.std is None
    assert profile.duplicate_count == 0


def test_preview_is_a_copy():
    frame = pd.DataFrame({"a": list(range(30))})
    preview = preview_frame(frame, 20)
    assert len(preview) == 20
    preview.loc[0, "a"] = -1
    assert frame.loc[0, "a"] == 0
