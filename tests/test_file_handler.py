"""CSV loading: type, empty files, encodings, and malformed tables."""

from __future__ import annotations

import pandas as pd
import pytest

from modules.file_handler import (
    FileLoadError,
    encodings_tried,
    load_csv_bytes,
    load_csv_path,
)
from tests.conftest import SAMPLE_DIR


def test_encoding_order():
    assert encodings_tried() == ("utf-8", "utf-8-sig", "latin-1")


def test_loads_utf8_csv():
    loaded = load_csv_bytes(b"name,age\nAda,30\n", "people.csv")
    assert loaded.encoding == "utf-8"
    assert loaded.filename == "people.csv"
    assert list(loaded.dataframe.columns) == ["name", "age"]
    assert loaded.dataframe.loc[0, "name"] == "Ada"
    assert loaded.memory_bytes > 0
    assert loaded.file_size_bytes == len(b"name,age\nAda,30\n")


def test_utf8_bom_does_not_rename_the_first_column():
    loaded = load_csv_bytes(b"\xef\xbb\xbfname,city\nAda,Colombo\n", "bom.csv")
    assert loaded.encoding == "utf-8-sig"
    assert list(loaded.dataframe.columns) == ["name", "city"]


def test_invalid_utf8_falls_back_to_latin1():
    loaded = load_csv_bytes(b"city\nCaf\xe9\n", "latin.csv")
    assert loaded.encoding == "latin-1"
    assert loaded.dataframe.loc[0, "city"] == "Café"


def test_empty_file():
    with pytest.raises(FileLoadError, match="empty"):
        load_csv_bytes(b"", "empty.csv")


def test_whitespace_only_file():
    with pytest.raises(FileLoadError, match="empty"):
        load_csv_bytes(b" \n\t\n", "blank.csv")


def test_header_only_is_a_valid_empty_table():
    loaded = load_csv_bytes(b"name,age\n", "header.csv")
    assert loaded.dataframe.shape == (0, 2)
    assert list(loaded.dataframe.columns) == ["name", "age"]


def test_rejects_non_csv_extension():
    with pytest.raises(FileLoadError, match="not a CSV"):
        load_csv_bytes(b"name,age\nAda,30\n", "notes.txt")


def test_rejects_uppercase_extension_is_accepted():
    loaded = load_csv_bytes(b"name\nAda\n", "PEOPLE.CSV")
    assert loaded.filename == "PEOPLE.CSV"


def test_malformed_csv_has_a_friendly_error():
    with pytest.raises(FileLoadError, match="could not be parsed"):
        load_csv_bytes(b'name,age\n"Ada,30\n', "broken.csv")


def test_extra_field_is_malformed():
    with pytest.raises(FileLoadError, match="could not be parsed"):
        load_csv_bytes(b"a,b\n1,2,3\n", "wide.csv")


def test_json_is_rejected():
    with pytest.raises(FileLoadError, match="JSON"):
        load_csv_bytes(b'{"name": "Ada"}\n', "data.csv")


def test_zip_workbook_is_rejected():
    with pytest.raises(FileLoadError, match="workbook"):
        load_csv_bytes(b"PK\x03\x04not-a-csv", "sheet.csv")


def test_semicolon_file_is_rejected():
    with pytest.raises(FileLoadError, match="semicolon"):
        load_csv_bytes(b"name;age\nAda;30\n", "semi.csv")


def test_duplicate_column_names():
    with pytest.raises(FileLoadError, match="same name"):
        load_csv_bytes(b"age,age\n1,2\n", "dupes.csv")


def test_oversize_file(monkeypatch):
    monkeypatch.setattr("modules.file_handler.MAX_FILE_BYTES", 8)
    with pytest.raises(FileLoadError, match="larger"):
        load_csv_bytes(b"name,age\nAda,30\n", "big.csv")


def test_missing_path():
    with pytest.raises(FileLoadError, match="Could not find"):
        load_csv_path(SAMPLE_DIR / "missing.csv")


def test_returned_frame_is_independent():
    loaded = load_csv_bytes(b"name\nAda\n", "one.csv")
    loaded.dataframe.loc[0, "name"] = "changed"
    again = load_csv_bytes(b"name\nAda\n", "one.csv")
    assert again.dataframe.loc[0, "name"] == "Ada"


def test_samples_load():
    customers = load_csv_path(SAMPLE_DIR / "customers.csv")
    sales = load_csv_path(SAMPLE_DIR / "sales.csv")
    assert customers.encoding == "utf-8"
    assert len(customers.dataframe) > 10
    assert "email" in customers.dataframe.columns
    assert "price" in sales.dataframe.columns
    assert isinstance(customers.dataframe, pd.DataFrame)
