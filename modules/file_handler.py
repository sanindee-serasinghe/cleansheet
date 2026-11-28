"""Load a CSV without changing its values.

The upload is decoded and parsed into a new dataframe. Callers keep that
dataframe as the original. Nothing in this module writes back to the file.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

MAX_FILE_BYTES = 50 * 1024 * 1024
_ENCODINGS = ("utf-8", "utf-8-sig", "latin-1")


class FileLoadError(Exception):
    """A problem the user can fix by choosing a different file.

    The message is safe to show in the interface. It does not include a
    traceback.
    """


@dataclass(frozen=True)
class LoadedCSV:
    """A parsed CSV plus the facts the dashboard shows about the file."""

    dataframe: pd.DataFrame
    filename: str
    encoding: str
    file_size_bytes: int
    memory_bytes: int


def format_bytes(size: int) -> str:
    """Turn a byte count into a short label such as ``12.4 KB``."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def dataframe_memory_bytes(frame: pd.DataFrame) -> int:
    """Deep memory use of a dataframe, including the Python objects in cells."""
    return int(frame.memory_usage(deep=True).sum())


def load_csv_path(path: str | Path) -> LoadedCSV:
    """Read a CSV from disk. Used for the bundled sample files."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileLoadError(f"Could not find {file_path.name}.")
    return load_csv_bytes(file_path.read_bytes(), file_path.name)


def load_csv_bytes(data: bytes, filename: str) -> LoadedCSV:
    """Validate, decode, and parse CSV bytes into a new dataframe.

    Encodings are tried in order: UTF-8, UTF-8 with a BOM, then Latin-1.
    Latin-1 accepts every byte, so the last step does not raise a decode
    error. A file that is still not a comma-separated table raises
    ``FileLoadError`` with a short explanation.
    """
    _check_filename(filename)
    if len(data) > MAX_FILE_BYTES:
        limit = MAX_FILE_BYTES // (1024 * 1024)
        raise FileLoadError(
            f"This file is larger than {limit} MB. CleanSheet loads the whole "
            "CSV into memory, so use a smaller file."
        )
    if data.startswith(b"PK\x03\x04"):
        raise FileLoadError(
            "This looks like a spreadsheet workbook, not a CSV. Export it as "
            "CSV and upload that file."
        )
    if not data or not data.strip():
        raise FileLoadError("This file is empty. Add a header row and at least one data row.")

    text, encoding = _decode(data)
    if not text.strip():
        raise FileLoadError("This file is empty. Add a header row and at least one data row.")
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        raise FileLoadError("This file looks like JSON. CleanSheet reads CSV files.")

    # pandas 3 will quietly use a ragged row as an index, or rename a repeated
    # header. Check the table with the csv module first so those cases stay errors.
    _validate_table(text)
    try:
        frame = pd.read_csv(io.StringIO(text))
    except pd.errors.EmptyDataError as exc:
        raise FileLoadError("This file has no rows or columns to read.") from exc
    except pd.errors.ParserError as exc:
        detail = str(exc).splitlines()[0][:180]
        raise FileLoadError(
            "This CSV could not be parsed. Check that commas and quotes line up. "
            f"Parser said: {detail}"
        ) from exc

    if frame.shape[1] == 1 and _looks_semicolon_separated(frame, text):
        raise FileLoadError(
            "This file looks semicolon-separated. CleanSheet reads comma-separated CSV files."
        )

    # The caller owns this copy. Later steps must not write into it.
    owned = frame.copy()
    return LoadedCSV(
        dataframe=owned,
        filename=filename,
        encoding=encoding,
        file_size_bytes=len(data),
        memory_bytes=dataframe_memory_bytes(owned),
    )


def _validate_table(text: str) -> None:
    """Reject ragged rows and repeated headers before pandas parses them."""
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        detail = str(exc).splitlines()[0][:180]
        raise FileLoadError(
            "This CSV could not be parsed. Check that commas and quotes line up. "
            f"Parser said: {detail}"
        ) from exc

    content = [row for row in rows if any(cell.strip() for cell in row)]
    if not content:
        raise FileLoadError("This file has no rows or columns to read.")

    header = content[0]
    width = len(header)
    if width == 0 or any(name.strip() == "" for name in header):
        raise FileLoadError(
            "This CSV is missing a column name. Give every column a name and upload it again."
        )
    if len(set(header)) != len(header):
        raise FileLoadError(
            "This CSV has two columns with the same name. Rename them so each "
            "name is unique, then upload the file again."
        )
    for row in content[1:]:
        if len(row) != width:
            raise FileLoadError(
                "This CSV could not be parsed. A row has "
                f"{len(row)} values but the header has {width}. "
                "Check that commas and quotes line up."
            )


def _check_filename(filename: str) -> None:
    if not filename or not str(filename).lower().endswith(".csv"):
        visible = filename or "(no name)"
        raise FileLoadError(f"{visible} is not a CSV file. Upload a file whose name ends in .csv.")


def _decode(data: bytes) -> tuple[str, str]:
    """Try UTF-8, then UTF-8-SIG, then Latin-1.

    UTF-8 can decode a BOM but leaves the ``U+FEFF`` character in the text,
    which would rename the first column. When that happens we fall through
    to UTF-8-SIG, which strips the BOM. Latin-1 is last because it never
    fails, even when the bytes were not Latin-1 text.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None and not text.startswith("\ufeff"):
        return text, "utf-8"

    try:
        return data.decode("utf-8-sig"), "utf-8-sig"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def _looks_semicolon_separated(frame: pd.DataFrame, text: str) -> bool:
    header = text.splitlines()[0] if text.splitlines() else ""
    column = str(frame.columns[0])
    return ";" in header or ";" in column


def encodings_tried() -> tuple[str, ...]:
    """The decode order, exposed for tests and the learning notes."""
    return _ENCODINGS
