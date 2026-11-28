"""Plotly figures. These functions do not modify the dataframe."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from modules.data_profiler import is_numeric_series

_LAYOUT = dict(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, Segoe UI, sans-serif", color="#1f2933", size=13),
    margin=dict(l=48, r=24, t=56, b=48),
)
_BAR = "#3d5a80"
_BAR_SOFT = "#6d8aab"


def missing_figure(frame: pd.DataFrame) -> go.Figure | None:
    """Bar chart of missing percent by column. ``None`` when there are no columns."""
    if frame.shape[1] == 0:
        return None
    percent = frame.isna().mean().mul(100.0).sort_values(ascending=False)
    figure = px.bar(
        x=percent.index.astype(str),
        y=percent.values,
        labels={"x": "Column", "y": "Missing %"},
    )
    figure.update_traces(marker_color=_BAR_SOFT)
    figure.update_layout(**_LAYOUT, title="Missing values by column", yaxis_range=[0, 100])
    return figure


def distribution_figures(frame: pd.DataFrame) -> list[go.Figure]:
    """One histogram per numeric column, NaNs omitted from the drawing only."""
    figures: list[go.Figure] = []
    for column in frame.columns:
        series = frame[column]
        if not is_numeric_series(series):
            continue
        values = series.dropna()
        if values.empty:
            continue
        bins = min(20, max(5, int(values.nunique())))
        figure = px.histogram(x=values, nbins=bins, labels={"x": str(column)})
        figure.update_traces(marker_color=_BAR)
        figure.update_layout(**_LAYOUT, title=f"Distribution of {column}", bargap=0.05)
        figures.append(figure)
    return figures


def category_figures(frame: pd.DataFrame, limit: int = 8) -> list[go.Figure]:
    """Top values for text columns that repeat. High-cardinality columns are skipped."""
    figures: list[go.Figure] = []
    for column in frame.columns:
        series = frame[column]
        if is_numeric_series(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        present = series.dropna()
        if present.empty:
            continue
        unique = int(present.nunique())
        if unique <= 1 or unique > 20:
            continue
        counts = present.astype(str).value_counts().head(10).sort_values(ascending=True)
        figure = px.bar(
            x=counts.values,
            y=counts.index.astype(str),
            orientation="h",
            labels={"x": "Rows", "y": str(column)},
        )
        figure.update_traces(marker_color=_BAR)
        figure.update_layout(**_LAYOUT, title=f"Most frequent values in {column}")
        figures.append(figure)
        if len(figures) >= limit:
            break
    return figures


def correlation_figure(frame: pd.DataFrame) -> go.Figure | None:
    """Pearson correlation for numeric columns that vary. Needs at least two."""
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column]
        if not is_numeric_series(series):
            continue
        present = series.dropna()
        if len(present) < 3 or int(present.nunique()) < 2:
            continue
        columns.append(str(column))
    if len(columns) < 2:
        return None
    corr = frame[columns].corr()
    figure = px.imshow(
        corr,
        text_auto=".2f",
        color_continuous_scale="Blues",
        zmin=-1,
        zmax=1,
        aspect="auto",
        labels={"color": "corr"},
    )
    figure.update_layout(**_LAYOUT, title="Correlation of numeric columns")
    return figure


def score_gauge(score: float) -> go.Figure:
    """A 0-100 gauge for the quality report."""
    if score >= 80:
        color = "#3d6b58"
    elif score >= 60:
        color = "#8a6a32"
    else:
        color = "#8f4d4d"
    figure = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": "", "font": {"size": 42, "color": "#1f2933"}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#9aa5b1"},
                "bar": {"color": color, "thickness": 0.35},
                "bgcolor": "#eef1f4",
                "borderwidth": 0,
                "steps": [
                    {"range": [0, 60], "color": "#f3e8e8"},
                    {"range": [60, 80], "color": "#f4efe4"},
                    {"range": [80, 100], "color": "#e5f0ea"},
                ],
            },
            title={"text": "Quality score (heuristic)", "font": {"size": 16, "color": "#52606d"}},
        )
    )
    figure.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        height=260,
        margin=dict(l=24, r=24, t=48, b=12),
    )
    return figure
