"""Missing values, duplicates, formatting, types, and invalid emails."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.file_handler import load_csv_path
from modules.issue_detector import (
    detect_duplicates,
    detect_formatting,
    detect_invalid_values,
    detect_missing,
    detect_type_issues,
    parse_number,
)
from tests.conftest import SAMPLE_DIR, unchanged


def test_missing_and_none_missing():
    frame = pd.DataFrame({"a": [1, None, 3], "b": ["x", "y", "z"]})
    same = unchanged(frame)
    found = detect_missing(frame)
    same()
    assert len(found) == 1
    assert found[0].column == "a"
    assert found[0].count == 1
    assert found[0].row_indices == (1,)
    assert detect_missing(pd.DataFrame({"a": [1, 2, 3]})) == []


def test_all_empty_column_is_entirely_missing():
    frame = pd.DataFrame({"notes": [None, None, None, None]})
    found = detect_missing(frame)
    assert found[0].count == 4
    assert found[0].percent == 100


def test_empty_frame_has_no_missing_columns():
    assert detect_missing(pd.DataFrame()) == []
    assert detect_missing(pd.DataFrame(columns=["a"])) == []


def test_full_duplicates_are_flagged_and_not_deleted():
    frame = pd.DataFrame({"name": ["Ada", "Ada", "Bea"], "city": ["A", "A", "B"]})
    same = unchanged(frame)
    report = detect_duplicates(frame)
    same()
    assert len(frame) == 3
    assert report.extra_row_count == 1
    assert report.rows_in_duplicate_groups == 2
    assert report.subset is None


def test_duplicates_on_selected_columns():
    frame = pd.DataFrame({"id": [1, 1, 2], "city": ["A", "B", "C"]})
    same = unchanged(frame)
    report = detect_duplicates(frame, subset=["id"])
    same()
    assert report.extra_row_count == 1
    assert report.subset == ("id",)
    assert detect_duplicates(frame).extra_row_count == 0


def test_empty_subset_does_not_mean_all_columns():
    frame = pd.DataFrame({"a": [1, 1]})
    report = detect_duplicates(frame, subset=[])
    assert report.extra_row_count == 0


def test_unknown_subset_column():
    frame = pd.DataFrame({"a": [1]})
    with pytest.raises(KeyError):
        detect_duplicates(frame, subset=["missing"])


def test_no_duplicates_and_empty_frame():
    frame = pd.DataFrame({"a": [1, 2, 3]})
    assert detect_duplicates(frame).extra_row_count == 0
    empty = detect_duplicates(pd.DataFrame(columns=["a", "b"]))
    assert empty.extra_row_count == 0
    assert empty.rows_in_duplicate_groups == 0


def test_variant_labels_whitespace_and_mixed_case():
    frame = pd.DataFrame({"location": ["Colombo", " colombo ", "COLOMBO", "Kandy"]})
    same = unchanged(frame)
    found = detect_formatting(frame)
    same()
    assert len(found) == 1
    column = found[0]
    assert column.whitespace_count == 1
    assert column.mixed_case
    assert column.groups[0].normalised_key == "colombo"
    assert column.groups[0].suggested == "Colombo"
    raws = {variant.raw for variant in column.groups[0].variants}
    assert raws == {"Colombo", " colombo ", "COLOMBO"}


def test_clean_text_has_no_formatting_issue():
    frame = pd.DataFrame({"city": ["Kandy", "Galle", "Kandy"]})
    assert detect_formatting(frame) == []


def test_numbers_stored_as_text_and_currency():
    frame = pd.DataFrame({"price": ["12.50 USD", "20", "1,200"]})
    same = unchanged(frame)
    found = detect_type_issues(frame)
    same()
    assert len(found) == 1
    assert found[0].kind == "numbers_as_text"
    assert found[0].unparsed_count == 0
    assert any("12.50 USD" in example for example in found[0].cleaned_examples)


def test_stray_text_in_a_numeric_column():
    frame = pd.DataFrame({"quantity": ["1", "2", "3", "4", "five"]})
    found = detect_type_issues(frame)
    assert found[0].kind == "stray_text"
    assert "five" in found[0].offending_values


def test_dates_stored_as_text():
    frame = pd.DataFrame(
        {
            "registered": ["2024-01-15", "15 Feb 2024", "03/04/2024", "not-a-date", "2024-05-01"],
        }
    )
    found = detect_type_issues(frame)
    assert found[0].kind == "dates_as_text"
    assert "not-a-date" in found[0].offending_values


def test_numeric_dtype_is_not_a_type_issue():
    frame = pd.DataFrame({"age": [1, 2, 3, 4, 5]})
    assert detect_type_issues(frame) == []


def test_invalid_emails_and_valid_emails():
    frame = pd.DataFrame(
        {
            "email": ["ada@example.com", "not-an-email", "bad@", "chathura@@example.com", None],
        }
    )
    same = unchanged(frame)
    found = detect_invalid_values(frame)
    same()
    assert found[0].count == 3
    values = {value for _, value in found[0].examples}
    assert "ada@example.com" not in values
    assert "not-an-email" in values


def test_non_email_column_is_ignored():
    frame = pd.DataFrame({"city": ["Colombo", "Kandy"]})
    assert detect_invalid_values(frame) == []


def test_parse_number():
    assert parse_number("12.50 USD") == 12.5
    assert parse_number("1,200") == 1200
    assert parse_number("five") is None
    assert parse_number("") is None
    assert parse_number(None) is None


def test_empty_and_all_empty_skip_text_checks():
    assert detect_formatting(pd.DataFrame()) == []
    assert detect_type_issues(pd.DataFrame({"a": [None, None]})) == []
    assert detect_invalid_values(pd.DataFrame({"email": [None, None]})) == []


def test_customers_sample_issues():
    frame = load_csv_path(SAMPLE_DIR / "customers.csv").dataframe
    same = unchanged(frame)
    assert detect_missing(frame)
    assert detect_duplicates(frame).extra_row_count >= 1
    formatting = detect_formatting(frame)
    location = next(item for item in formatting if item.column == "location")
    assert any(group.normalised_key == "colombo" for group in location.groups)
    assert detect_invalid_values(frame)[0].count >= 2
    dates = detect_type_issues(frame)
    assert any(item.kind == "dates_as_text" for item in dates)
    same()


def test_sales_sample_issues():
    frame = load_csv_path(SAMPLE_DIR / "sales.csv").dataframe
    same = unchanged(frame)
    assert detect_missing(frame)
    assert detect_duplicates(frame).extra_row_count >= 1
    kinds = {item.column: item.kind for item in detect_type_issues(frame)}
    assert kinds["quantity"] == "stray_text"
    assert kinds["price"] == "stray_text"
    assert kinds["sales_date"] == "dates_as_text"
    assert any(item.column == "product" for item in detect_formatting(frame))
    same()
