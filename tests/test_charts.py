"""Chart builders return figures and leave the frame alone."""

from __future__ import annotations

import pandas as pd

from components.charts import (
    category_figures,
    correlation_figure,
    distribution_figures,
    missing_figure,
    score_gauge,
)
from modules.file_handler import load_csv_path
from tests.conftest import SAMPLE_DIR, unchanged


def test_customer_charts():
    frame = load_csv_path(SAMPLE_DIR / "customers.csv").dataframe
    same = unchanged(frame)
    missing = missing_figure(frame)
    assert missing is not None
    assert missing.data
    assert distribution_figures(frame)
    assert category_figures(frame)
    assert correlation_figure(frame) is not None
    gauge = score_gauge(80)
    assert gauge.data
    same()


def test_sales_has_no_numeric_charts_until_types_are_fixed():
    frame = load_csv_path(SAMPLE_DIR / "sales.csv").dataframe
    assert distribution_figures(frame) == []
    assert correlation_figure(frame) is None
    assert missing_figure(frame) is not None


def test_empty_and_no_numeric():
    assert missing_figure(pd.DataFrame()) is None
    text = pd.DataFrame({"city": ["A", "A", "B"]})
    assert distribution_figures(text) == []
    assert correlation_figure(text) is None
    assert category_figures(text)


def test_tiny_frame():
    frame = pd.DataFrame({"a": [1], "b": ["x"]})
    assert distribution_figures(frame)
    assert correlation_figure(frame) is None
