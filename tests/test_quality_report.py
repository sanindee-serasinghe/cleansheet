"""The heuristic score and the counts that feed it."""

from __future__ import annotations

import pandas as pd

from modules.quality_report import WEIGHTS, build_quality_report
from tests.conftest import unchanged


def test_weights_sum_to_100():
    assert sum(WEIGHTS.values()) == 100


def test_clean_frame_scores_100():
    frame = pd.DataFrame(
        {
            "a": [1, 2, 3, 4, 5, 6],
            "b": ["x", "y", "z", "x", "y", "z"],
        }
    )
    same = unchanged(frame)
    report = build_quality_report(frame)
    same()
    assert report.score == 100
    assert report.missing_cells == 0
    assert report.duplicate_rows == 0
    assert report.formatting_columns == 0
    assert report.type_columns == 0
    assert report.outlier_values == 0
    assert "heuristic" in report.formula.lower()


def test_missing_penalty_is_weight_times_rate():
    # 4 missing cells out of 8. No other penalties: 4 numbers are too few for outliers.
    frame = pd.DataFrame({"notes": [None, None, None, None], "n": [1, 2, 3, 4]})
    report = build_quality_report(frame)
    assert report.missing_cells == 4
    assert report.rates["missing"] == 0.5
    assert report.penalties["missing"] == 15
    assert report.score == 85


def test_duplicate_penalty():
    frame = pd.DataFrame({"city": ["Colombo", "Colombo"], "n": [10, 10]})
    report = build_quality_report(frame)
    assert report.duplicate_rows == 1
    assert report.rows_in_duplicate_groups == 2
    assert report.rates["duplicates"] == 0.5
    assert report.penalties["duplicates"] == 12.5
    assert report.score == 87.5


def test_formatting_penalty():
    frame = pd.DataFrame(
        {
            "city": ["Colombo", " colombo ", "COLOMBO", "Kandy"],
            "n": [1, 2, 3, 4],
        }
    )
    report = build_quality_report(frame)
    assert report.formatting_columns == 1
    assert report.rates["formatting"] == 0.5
    assert report.penalties["formatting"] == 7.5
    assert report.score == 92.5


def test_empty_frame_scores_100_and_says_so():
    report = build_quality_report(pd.DataFrame())
    assert report.score == 100
    assert report.rows == 0
    assert any("no cells" in note.lower() for note in report.notes)


def test_no_numeric_columns_have_no_outlier_penalty():
    frame = pd.DataFrame({"city": ["A", "B", "C", "D", "E", "F"]})
    report = build_quality_report(frame)
    assert report.suitable_numeric_columns == 0
    assert report.outlier_values == 0
    assert report.rates["outliers"] == 0
    assert any("outlier" in note.lower() for note in report.notes)


def test_score_drops_when_missing_values_are_added():
    clean = pd.DataFrame({"a": [1, 2, 3, 4, 5, 6], "b": [1, 2, 3, 4, 5, 6]})
    dirty = clean.copy()
    dirty.loc[0, "a"] = None
    assert build_quality_report(dirty).score < build_quality_report(clean).score


def test_score_stays_in_range():
    frame = pd.DataFrame(
        {
            "city": ["Colombo", " colombo ", None, "COLOMBO"],
            "price": ["12.50 USD", "five", "20", None],
            "n": [1, 2, 3, 1000],
        }
    )
    report = build_quality_report(frame)
    assert 0 <= report.score <= 100
