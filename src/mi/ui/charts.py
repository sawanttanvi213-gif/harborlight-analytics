"""Shared Plotly styling and cached dataset loaders for the analytics pages."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ..analytics import bundle as bundle_mod
from ..analytics.datasets import validate_dataset
from ..analytics.validation import validate_performance_csv
from .theme import CHART_COLORS, FONT_FAMILY, PALETTE

COLORS = CHART_COLORS


def _wrap_title(text: str, width: int = 36) -> str:
    """Plotly titles do not wrap; break long ones so they stay readable in half-width columns."""
    if not text or "<br>" in text or len(text) <= width:
        return text
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return "<br>".join(lines + [line])


def style(fig: go.Figure, height: int = 340, title: str | None = None) -> go.Figure:
    if title:
        fig.update_layout(title=title)
    text = _wrap_title(fig.layout.title.text or "")
    if text:
        fig.update_layout(title=dict(text=text, x=0, xanchor="left"))
    top = 16 if not text else 40 + 18 * text.count("<br>")
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=top, b=8),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=FONT_FAMILY, size=12, color=PALETTE["ink"]),
                      legend=dict(orientation="h", yanchor="top", y=-0.32, x=0),
                      title_font=dict(size=15, color=PALETTE["plum"]), colorway=CHART_COLORS,
                      hoverlabel=dict(bgcolor=PALETTE["bg"], bordercolor=PALETTE["line"],
                                      font=dict(family=FONT_FAMILY, color=PALETTE["plum"])))
    fig.update_xaxes(gridcolor=PALETTE["grid"], zeroline=False, automargin=True, linecolor=PALETTE["line"],
                     tickfont=dict(color=PALETTE["muted"]))
    fig.update_yaxes(gridcolor=PALETTE["grid"], zeroline=False, linecolor=PALETTE["line"],
                     tickfont=dict(color=PALETTE["muted"]))
    return fig


# Saved datasets are immutable (a new upload is a new ID), so the ID is a safe cache key. The underscore
# argument is not hashed by Streamlit, which avoids hashing multi-megabyte CSV text on every rerun.
@st.cache_data(show_spinner=False, max_entries=24)
def perf_frame(dataset_id: str, _csv_text: str) -> pd.DataFrame | None:
    df, _ = validate_performance_csv(_csv_text)
    return None if df is None else bundle_mod.yoy.from_performance(df)


@st.cache_data(show_spinner=False, max_entries=24)
def analytics_frame(dataset_id: str, kind: str, _csv_text: str) -> pd.DataFrame | None:
    if kind == "clickstream":
        from ..analytics.clickstream import validate_clickstream
        df, _ = validate_clickstream(_csv_text)
        return df
    df, _ = validate_dataset(kind, _csv_text)
    return df


def frame_for(ds: dict) -> pd.DataFrame | None:
    if "kind" in ds:
        return analytics_frame(ds["id"], ds["kind"], ds["csv_text"])
    return perf_frame(ds["id"], ds["csv_text"])


def pct_config(label: str) -> st.column_config.NumberColumn:
    return st.column_config.NumberColumn(label, format="percent")


def money_config(label: str) -> st.column_config.NumberColumn:
    return st.column_config.NumberColumn(label, format="dollar")


def int_config(label: str) -> st.column_config.NumberColumn:
    return st.column_config.NumberColumn(label, format="localized")
