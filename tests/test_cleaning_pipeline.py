"""Replay, undo, and reset always start from the original frame."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from modules.cleaning_pipeline import (
    apply_operation,
    commit_operation,
    make_spec,
    replay,
)
from tests.conftest import unchanged


def _specs():
    fill = make_spec("missing", ["age"], "median")
    duplicates = make_spec("duplicates", (), "full")
    return fill, duplicates


def test_replay_undo_and_reset_do_not_touch_the_original():
    frame = pd.DataFrame({"age": [10.0, 10.0, None], "city": ["A", "A", "B"]})
    same = unchanged(frame)
    fill, duplicates = _specs()
    filled = replay(frame, [fill])
    both = replay(frame, [fill, duplicates])
    reset = replay(frame, [])
    same()
    assert filled["age"].isna().sum() == 0
    assert len(both) == 2
    pd.testing.assert_frame_equal(reset, frame)


def test_commit_records_the_audit_fields():
    frame = pd.DataFrame({"age": [1.0, None], "city": ["A", "B"]})
    spec = make_spec("missing", ["age"], "custom", custom="0")
    when = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    result, record = commit_operation(frame, spec, when=when)
    assert result.loc[1, "age"] == 0
    assert record.name == "Fill missing with a custom value"
    assert record.columns == ("age",)
    assert record.method == "custom"
    assert record.parameters == (("custom", "0"),)
    assert record.rows_affected == 1
    assert record.cells_affected == 1
    assert record.timestamp == "2026-12-11T12:00:00+00:00"
    payload = record.as_dict()
    assert payload["operation"] == record.name
    assert payload["parameters"] == {"custom": "0"}
    assert "age" in record.summary


def test_pipeline_replays_text_conversion_and_outliers_in_order():
    frame = pd.DataFrame(
        {
            "city": [" Colombo ", "Colombo", "Kandy"],
            "qty": ["1", "five", "3"],
            "value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100][:3],
        }
    )
    # The value column is too short for outlier removal; use a longer frame below.
    text = make_spec("text", ["city"], "strip")
    converted = make_spec("convert", ["qty"], "float")
    cleaned = replay(frame, [text, converted])
    assert list(cleaned["city"]) == ["Colombo", "Colombo", "Kandy"]
    assert pd.isna(cleaned.loc[1, "qty"])
    assert cleaned.loc[0, "qty"] == 1

    long = pd.DataFrame({"value": [1, 2, 3, 4, 5, 6, 7, 8, 9, 100]})
    removed = replay(long, [make_spec("outliers", ["value"], "remove", rule="iqr")])
    assert 100 not in set(removed["value"])
    capped = replay(long, [make_spec("outliers", ["value"], "cap", lower="10", upper="90")])
    assert len(capped) == len(long)
    assert capped["value"].max() < 100


def test_apply_operation_matches_replay_of_one_step():
    frame = pd.DataFrame({"city": ["A", "A", None]})
    spec = make_spec("missing", ["city"], "mode")
    direct = apply_operation(frame, spec).frame
    pd.testing.assert_frame_equal(direct, replay(frame, [spec]))
