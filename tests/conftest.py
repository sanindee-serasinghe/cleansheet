"""Shared paths and a copy helper for immutability checks."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "sample_data"


def unchanged(frame: pd.DataFrame):
    """Return a copy and an assertion callback that the original was not edited."""
    original = frame.copy(deep=True)

    def assert_same() -> None:
        pd.testing.assert_frame_equal(frame, original)

    return assert_same
