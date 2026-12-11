"""Exports match the applied steps, and CSV formula injection is prefixed."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from modules.cleaning_pipeline import commit_operation, make_spec, replay
from modules.exporters import (
    audit_log_csv,
    audit_log_json,
    export_filename,
    frame_to_csv,
    neutralize_formula,
    quality_report_json,
    quality_report_markdown,
)


def test_formula_prefix_spares_real_numbers():
    assert neutralize_formula("=1+1") == "'=1+1"
    assert neutralize_formula("+cmd") == "'+cmd"
    assert neutralize_formula("-2+3") == "'-2+3"
    assert neutralize_formula("@SUM(A1)") == "'@SUM(A1)"
    assert neutralize_formula("Ada") == "Ada"
    frame = pd.DataFrame({"note": ["=1+1", "Ada"], "amount": [-12.5, 3.0]})
    exported = frame_to_csv(frame)
    parsed = pd.read_csv(pd.io.common.StringIO(exported))
    assert parsed.loc[0, "note"] == "'=1+1"
    assert parsed.loc[1, "note"] == "Ada"
    assert parsed.loc[0, "amount"] == -12.5


def test_cleaned_csv_matches_the_replayed_frame():
    frame = pd.DataFrame({"age": [1.0, None, 3.0], "city": ["A", "A", "B"]})
    spec = make_spec("missing", ["age"], "median")
    cleaned = replay(frame, [spec])
    parsed = pd.read_csv(pd.io.common.StringIO(frame_to_csv(cleaned)))
    assert list(parsed["age"]) == [1.0, 2.0, 3.0]
    assert list(parsed["city"]) == ["A", "A", "B"]


def test_audit_log_and_quality_report_list_the_applied_step():
    frame = pd.DataFrame({"age": [1.0, None], "note": ["=cmd", "ok"]})
    spec = make_spec("missing", ["age"], "custom", custom="9")
    when = datetime(2026, 12, 11, tzinfo=UTC)
    _cleaned, record = commit_operation(frame, spec, when=when)
    log = json.loads(audit_log_json([record]))
    assert log[0]["operation"] == "Fill missing with a custom value"
    assert log[0]["rows_affected"] == 1
    assert log[0]["parameters"] == {"custom": "9"}
    log_csv = pd.read_csv(pd.io.common.StringIO(audit_log_csv([record])))
    assert log_csv.loc[0, "operation"] == record.name
    assert log_csv.loc[0, "cells_affected"] == 1
    cleaned = replay(frame, [spec])
    markdown = quality_report_markdown("people.csv", frame, cleaned, [record], when=when)
    assert "Fill missing with a custom value" in markdown
    assert "heuristic" in markdown.lower()
    payload = json.loads(quality_report_json("people.csv", frame, cleaned, [record], when=when))
    assert payload["original"]["missing_cells"] == 1
    assert payload["cleaned"]["missing_cells"] == 0
    assert payload["operations"][0]["method"] == "custom"
    assert export_filename("people.csv", ".csv", when) == "people_cleaned_20261211.csv"


def test_audit_csv_prefixes_a_formula_like_column_name():
    frame = pd.DataFrame({"=cmd": [1.0, None]})
    spec = make_spec("missing", ["=cmd"], "custom", custom="0")
    _frame, record = commit_operation(frame, spec)
    exported = audit_log_csv([record])
    assert "'=cmd" in exported
