"""Plotly charts in the look of the app."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .data import split_name

INK, BLUE, GREY, GRID, PAPER = "#191919", "#1648d8", "#8b877c", "#e6e2d8", "rgba(0,0,0,0)"
BAND = "rgba(22,72,216,0.13)"


def _figure(height: int, unit: str = "") -> go.Figure:
    figure = go.Figure()
    axis = dict(gridcolor=GRID, zeroline=False, linecolor=GRID, tickfont=dict(size=12, color="#66645d"))
    figure.update_layout(
        height=height, paper_bgcolor=PAPER, plot_bgcolor=PAPER, margin=dict(l=8, r=8, t=34, b=8),
        font=dict(family="Inter, system-ui, sans-serif", size=13, color=INK), hovermode="x unified",
        hoverlabel=dict(bgcolor="#fff", bordercolor=GRID), xaxis=axis, yaxis={**axis, "title": unit, "automargin": True},
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, traceorder="normal"),
    )
    return figure


def _line(figure, x, y, name, color, width=2.0, dash=None, decimals=2, **more):
    figure.add_trace(go.Scatter(x=x, y=y, name=name, mode="lines", line=dict(color=color, width=width, dash=dash),
                                hovertemplate=f"%{{y:.{decimals}f}}", **more))


def _band(figure, table, level):
    figure.add_trace(go.Scatter(x=[*table.index, *table.index[::-1]], y=[*table.high, *table.low[::-1]], fill="toself",
                                fillcolor=BAND, line=dict(width=0), hoverinfo="skip", name=f"{level:.0%} range"))


def timeline(history: pd.Series, table: pd.DataFrame, level: float, unit: str) -> go.Figure:
    figure = _figure(420, unit)
    _band(figure, table, level)
    _line(figure, history.index, history, "Measured", INK, 1.3)
    _line(figure, table.index, table.normal, "Normal", GREY, 1.5, "dot")
    _line(figure, table.index, table.forecast, "Forecast", BLUE, 1.8)
    length = table.index[-1] - table.index[0]  # open on the recent past; zoom out for the rest
    figure.update_xaxes(range=[max(history.index[0], table.index[0] - 2 * length), table.index[-1]])
    return figure


def years(history: pd.Series, table: pd.DataFrame, level: float, unit: str) -> go.Figure:
    """Every measured year on top of each other, and the forecast across them."""
    figure = _figure(420, unit)
    place = lambda index: pd.to_datetime(index.dayofyear - 1, unit="D", origin="2000-01-01")  # noqa: E731
    for number, (year, part) in enumerate(history.groupby(history.index.year)):
        _line(figure, place(part.index), part.rolling(7, center=True, min_periods=1).mean(), "Earlier years", "#bdb8ab", 1,
              showlegend=number == 0, legendgroup="past", hoverinfo="skip")
    for number, (year, part) in enumerate(table.groupby(table.index.year)):
        smooth = part.forecast.rolling(7, center=True, min_periods=1).mean()
        _line(figure, place(part.index), smooth, "Forecast", BLUE, 2.4, showlegend=number == 0, legendgroup="now")
    figure.update_xaxes(tickformat="%b", dtick="M1")
    figure.update_xaxes(hoverformat="%d %b")
    return figure


def effects(values: pd.Series, unit: str) -> go.Figure:
    values = values[values.abs() >= 0.005 * values.abs().max()].head(8)[::-1]
    names = [split_name(name)[0] for name in values.index]
    figure = _figure(70 + 38 * len(values))
    figure.add_trace(go.Bar(x=values, y=names, orientation="h", marker=dict(color=BLUE, cornerradius=3), width=0.55,
                            text=[f"{v:+.2f}" for v in values], textposition="outside", cliponaxis=False,
                            hovertemplate="%{y}: %{x:+.3f} " + unit + "<extra></extra>"))
    reach = values.abs().max() * 1.25
    figure.update_layout(hovermode="closest", showlegend=False, margin=dict(t=8))
    figure.update_xaxes(title=f"Push on the average ({unit})" if unit else "Push on the average",
                        range=[min(values.min() * 1.25, -0.12 * reach), max(values.max() * 1.25, 0.12 * reach)])
    figure.add_vline(x=0, line=dict(color=INK, width=1))
    return figure


def test(table: pd.DataFrame, level: float, unit: str) -> go.Figure:
    figure = _figure(360, unit)
    _band(figure, table, level)
    _line(figure, table.index, table.measured, "Measured", INK, 1.3)
    _line(figure, table.index, table.forecast, "Forecast made without seeing it", BLUE, 1.8)
    return figure
