"""Flag data issues and suggest fixes. Never edit the dataframe.

Each detector returns a description of what it found. Suggestions are text
for a person to review. Applying them is phase 4, so nothing here assigns
back into a column.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

import pandas as pd

_MAX_EXAMPLES = 30
_MAX_INDEXES = 200

# A simple check, not an RFC 5322 parser. It rejects missing @, missing dots,
# spaces, and a second @. It accepts ordinary mailbox@host.tld addresses.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_EMAIL_RE = re.compile(EMAIL_PATTERN)

_DATE_HINT = re.compile(
    r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2})"
    r"|(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4})"
    r"|(?:\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})"
    r"|(?:[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})"
)
_CURRENCY = re.compile(r"(?i)\b(?:usd|eur|gbp|lkr|rs\.?|aud|cad)\b")
_PLAIN_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")
_CURRENCY_SYMBOL = re.compile("^[\\$\\u00a3\\u20ac\\u00a5]\\s*")

# Share of non-null values that must parse before we call the column a type issue.
_DATE_RATIO = 0.6
_STRAY_RATIO = 0.5


@dataclass(frozen=True)
class MissingColumn:
    column: str
    count: int
    percent: float
    row_indices: tuple[Any, ...]


@dataclass(frozen=True)
class DuplicateReport:
    """Duplicate rows. Nothing is deleted.

    ``extra_row_count`` is the number of rows beyond the first copy. That is
    what ``DataFrame.duplicated()`` counts, and what a later drop would remove.
    ``rows_in_duplicate_groups`` counts every row that shares a key with
    another row, including the first copy.
    """

    subset: tuple[str, ...] | None
    extra_row_count: int
    rows_in_duplicate_groups: int
    row_indices: tuple[Any, ...]
    sample_groups: tuple[tuple[Any, ...], ...]


@dataclass(frozen=True)
class Variant:
    raw: str
    count: int


@dataclass(frozen=True)
class VariantGroup:
    """Several spellings that collapse to one normalised key."""

    normalised_key: str
    suggested: str
    variants: tuple[Variant, ...]
    has_whitespace: bool
    has_mixed_case: bool


@dataclass(frozen=True)
class FormattingColumn:
    column: str
    whitespace_count: int
    whitespace_examples: tuple[tuple[Any, str], ...]
    mixed_case: bool
    groups: tuple[VariantGroup, ...]

    @property
    def has_issue(self) -> bool:
        return self.whitespace_count > 0 or bool(self.groups)


@dataclass(frozen=True)
class TypeIssue:
    """A text column that looks numeric or like dates, plus the values that do not fit."""

    column: str
    kind: str
    summary: str
    suggested_conversion: str
    parsed_count: int
    unparsed_count: int
    offending_values: tuple[str, ...]
    cleaned_examples: tuple[str, ...]


@dataclass(frozen=True)
class InvalidColumn:
    column: str
    rule: str
    pattern: str
    count: int
    examples: tuple[tuple[Any, str], ...]


def detect_missing(frame: pd.DataFrame) -> list[MissingColumn]:
    """Columns that contain at least one missing value."""
    rows = len(frame)
    findings: list[MissingColumn] = []
    for column in frame.columns:
        series = frame[column]
        missing = series.isna()
        count = int(missing.sum())
        if count == 0:
            continue
        findings.append(
            MissingColumn(
                column=str(column),
                count=count,
                percent=(count / rows * 100.0) if rows else 0.0,
                row_indices=tuple(series.index[missing].tolist()[:_MAX_INDEXES]),
            )
        )
    return findings


def detect_duplicates(
    frame: pd.DataFrame,
    subset: list[str] | tuple[str, ...] | None = None,
) -> DuplicateReport:
    """Find duplicate rows, or duplicates on a chosen set of columns.

    An empty ``subset`` means the user has not chosen columns yet, so the
    report is empty. It does not mean "all columns". Pass ``subset=None``
    for a full-row comparison. The dataframe is not modified.
    """
    chosen: tuple[str, ...] | None
    if subset is None:
        chosen = None
    else:
        chosen = tuple(subset)
        unknown = [column for column in chosen if column not in frame.columns]
        if unknown:
            raise KeyError(f"Unknown columns: {unknown}")
        if not chosen:
            return DuplicateReport((), 0, 0, (), ())

    if len(frame) == 0:
        return DuplicateReport(chosen, 0, 0, (), ())

    extra = frame.duplicated(subset=list(chosen) if chosen is not None else None, keep="first")
    grouped = frame.duplicated(subset=list(chosen) if chosen is not None else None, keep=False)
    return DuplicateReport(
        subset=chosen,
        extra_row_count=int(extra.sum()),
        rows_in_duplicate_groups=int(grouped.sum()),
        row_indices=tuple(frame.index[grouped].tolist()[:_MAX_INDEXES]),
        sample_groups=_sample_groups(frame, grouped, chosen),
    )


def detect_formatting(frame: pd.DataFrame) -> list[FormattingColumn]:
    """Leading or trailing spaces, repeated spaces, mixed case, and variant labels.

    Variant labels are grouped by a normalised key: strip, collapse internal
    whitespace, then casefold. ``Colombo``, `` colombo ``, and ``COLOMBO``
    share the key ``colombo``. The suggested value is the most common cleaned
    spelling. On a tie, a simple capitalised form wins, then alphabetical
    order. The suggestion is for review. It is not applied.
    """
    findings: list[FormattingColumn] = []
    for column in frame.columns:
        series = frame[column]
        if not _is_text(series):
            continue
        report = _formatting_column(str(column), series)
        if report.has_issue:
            findings.append(report)
    return findings


def detect_type_issues(frame: pd.DataFrame) -> list[TypeIssue]:
    """Numbers stored as text, dates stored as text, and stray text in a numeric column.

    Only text columns are inspected. A column pandas has already stored as a
    number is left alone. Thresholds are heuristics: at least 60% of non-null
    values must look like dates, or at least 50% must parse as numbers.
    """
    findings: list[TypeIssue] = []
    for column in frame.columns:
        series = frame[column]
        if not _is_text(series):
            continue
        issue = _type_issue(str(column), series)
        if issue is not None:
            findings.append(issue)
    return findings


def detect_invalid_values(frame: pd.DataFrame) -> list[InvalidColumn]:
    """Emails that fail ``EMAIL_PATTERN`` in columns that look like email.

    A column looks like email when its name contains "email", or when at
    least half of its non-null values contain ``@``. The pattern is a simple
    filter, not a full address validator.
    """
    findings: list[InvalidColumn] = []
    for column in frame.columns:
        series = frame[column]
        if not _is_text(series) or not _email_like(str(column), series):
            continue
        examples: list[tuple[Any, str]] = []
        for index, raw in series.dropna().items():
            text = str(raw)
            candidate = text.strip()
            if candidate and _EMAIL_RE.fullmatch(candidate):
                continue
            if not candidate and series.isna().loc[index]:
                continue
            examples.append((index, text))
        if not examples:
            continue
        findings.append(
            InvalidColumn(
                column=str(column),
                rule="email",
                pattern=EMAIL_PATTERN,
                count=len(examples),
                examples=tuple(examples[:_MAX_EXAMPLES]),
            )
        )
    return findings


def _formatting_column(column: str, series: pd.Series) -> FormattingColumn:
    whitespace: list[tuple[Any, str]] = []
    grouped: dict[str, list[tuple[Any, str]]] = {}
    for index, raw in series.dropna().items():
        text = str(raw)
        key = _normalise_key(text)
        if _has_spacing_issue(text):
            whitespace.append((index, text))
        if not key:
            continue
        grouped.setdefault(key, []).append((index, text))

    groups: list[VariantGroup] = []
    mixed_case = False
    for key, cells in grouped.items():
        counts = Counter(text for _, text in cells)
        raw_forms = list(counts)
        spacing = any(_has_spacing_issue(text) for text in raw_forms)
        stripped_forms = {_clean_spaces(text) for text in raw_forms}
        folded = {form.casefold() for form in stripped_forms}
        case_clash = len(stripped_forms) > 1 and len(folded) == 1
        if len(raw_forms) == 1 and not spacing:
            continue
        if case_clash:
            mixed_case = True
        groups.append(
            VariantGroup(
                normalised_key=key,
                suggested=_suggest(counts),
                variants=tuple(Variant(raw, count) for raw, count in counts.most_common()),
                has_whitespace=spacing,
                has_mixed_case=case_clash,
            )
        )

    return FormattingColumn(
        column=column,
        whitespace_count=len(whitespace),
        whitespace_examples=tuple(whitespace[:_MAX_EXAMPLES]),
        mixed_case=mixed_case,
        groups=tuple(groups),
    )


def _type_issue(column: str, series: pd.Series) -> TypeIssue | None:
    present = series.dropna()
    total = int(present.shape[0])
    if total == 0:
        return None

    parsed_numbers: list[tuple[str, float]] = []
    failed_numbers: list[str] = []
    date_ok = 0
    date_bad: list[str] = []
    for raw in present.tolist():
        text = str(raw).strip()
        number = parse_number(text)
        if number is None:
            failed_numbers.append(text)
        else:
            parsed_numbers.append((text, number))
        if _looks_like_date(text) and _parses_as_date(text):
            date_ok += 1
        else:
            date_bad.append(text)

    numeric_ratio = len(parsed_numbers) / total
    date_ratio = date_ok / total

    if date_ratio >= _DATE_RATIO and date_ratio >= numeric_ratio:
        offending = tuple(dict.fromkeys(date_bad))
        return TypeIssue(
            column=column,
            kind="dates_as_text",
            summary=(f"{date_ok} of {total} non-null values look like dates stored as text."),
            suggested_conversion=(
                "Parse as datetimes. Mixed formats may be present, so confirm the "
                "day-month order before converting. Values that do not parse are "
                "listed and would stay as text."
            ),
            parsed_count=date_ok,
            unparsed_count=total - date_ok,
            offending_values=offending[:_MAX_EXAMPLES],
            cleaned_examples=(),
        )

    if numeric_ratio < _STRAY_RATIO:
        return None

    cleaned = tuple(
        f"{text} -> {number:g}" for text, number in parsed_numbers if _needs_number_cleaning(text)
    )
    unique_cleaned = tuple(dict.fromkeys(cleaned))
    offending = tuple(dict.fromkeys(failed_numbers))
    if numeric_ratio == 1.0:
        kind = "numbers_as_text"
        summary = f"All {total} non-null values are numbers stored as text."
        suggestion = (
            "Convert to float after removing currency symbols, currency codes, "
            "thousands separators, and a trailing percent sign. Review the "
            "mapping before applying it."
        )
    else:
        kind = "stray_text"
        summary = (
            f"{len(parsed_numbers)} of {total} non-null values parse as numbers. "
            f"{len(failed_numbers)} do not and are listed as stray text."
        )
        suggestion = (
            "Most values look numeric. Convert the parseable ones after stripping "
            "currency marks, and review the values that do not parse. Nothing is "
            "converted automatically."
        )
    return TypeIssue(
        column=column,
        kind=kind,
        summary=summary,
        suggested_conversion=suggestion,
        parsed_count=len(parsed_numbers),
        unparsed_count=len(failed_numbers),
        offending_values=offending[:_MAX_EXAMPLES],
        cleaned_examples=unique_cleaned[:_MAX_EXAMPLES],
    )


def parse_number(value: object) -> float | None:
    """Parse a number that may contain a currency mark or thousands separators.

    Returns ``None`` for blanks, booleans, and text such as ``"five"``.
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "")
    text = _CURRENCY.sub("", text).strip()
    text = text.replace("%", "").strip()
    text = _CURRENCY_SYMBOL.sub("", text).strip()
    if not _PLAIN_NUMBER.fullmatch(text):
        return None
    return float(text)


def _needs_number_cleaning(text: str) -> bool:
    compact = text.strip().replace(",", "")
    return parse_number(text) is not None and _PLAIN_NUMBER.fullmatch(compact) is None


def _looks_like_date(text: str) -> bool:
    return _DATE_HINT.search(text.strip()) is not None


def _parses_as_date(text: str) -> bool:
    parsed = pd.to_datetime(text, errors="coerce", format="mixed")
    return not pd.isna(parsed)


def _normalise_key(value: str) -> str:
    return _clean_spaces(value).casefold()


def _clean_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _has_spacing_issue(value: str) -> bool:
    return value != _clean_spaces(value)


def _suggest(counts: Counter[str]) -> str:
    totals: Counter[str] = Counter()
    for raw, count in counts.items():
        totals[_clean_spaces(raw)] += count

    def sort_key(item: tuple[str, int]) -> tuple[int, int, str]:
        text, count = item
        simple_title = bool(text) and text == text[:1].upper() + text[1:].lower()
        return (-count, 0 if simple_title else 1, text.casefold())

    return sorted(totals.items(), key=sort_key)[0][0]


def _sample_groups(
    frame: pd.DataFrame,
    mask: pd.Series,
    subset: tuple[str, ...] | None,
    limit: int = 5,
) -> tuple[tuple[Any, ...], ...]:
    if not bool(mask.any()):
        return ()
    keys = list(subset) if subset is not None else list(frame.columns)
    grouped = frame.loc[mask].groupby(keys, dropna=False, sort=False)
    samples: list[tuple[Any, ...]] = []
    for _, group in grouped:
        samples.append(tuple(group.index.tolist()[:10]))
        if len(samples) >= limit:
            break
    return tuple(samples)


def _is_text(series: pd.Series) -> bool:
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return False
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    return bool(pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series))


def _email_like(name: str, series: pd.Series) -> bool:
    if "email" in name.casefold():
        return True
    texts = series.dropna().map(lambda value: str(value).strip())
    texts = texts[texts != ""]
    if texts.empty:
        return False
    return float(texts.str.contains("@", regex=False).mean()) >= 0.5
