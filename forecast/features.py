"""Turn the driver columns into model inputs."""
from __future__ import annotations

import numpy as np
import pandas as pd

CYCLES = {"Year": 365.2425, "Week": 7.0, "Day": 1.0}  # length in days


def step_days(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    return float(np.median(np.diff(index.values)) / np.timedelta64(1, "D")) or 1.0


def default_cycles(index: pd.DatetimeIndex) -> tuple[str, ...]:
    """Cycles the history is long and fine enough to show. The weekly one is left to the user."""
    span, step = (index[-1] - index[0]).days, step_days(index)
    cycles = []
    if span >= 540 and step <= 92:
        cycles.append("Year")
    if step <= 0.25 and span >= 3:
        cycles.append("Day")
    return tuple(cycles)


def build(drivers: pd.DataFrame, windows=(3, 7), cycles=("Year",), before: pd.DataFrame | None = None):
    """Returns (inputs, source), where source maps each input to the driver it came from.

    `before` holds the rows just before the first one, so that the running means
    of a scenario start with the last measurements and not from nothing.
    """
    step = step_days(drivers.index)
    table = drivers
    if before is not None:
        lead = before[before.index < drivers.index[0]].tail(max(windows, default=1) - 1)
        gap = (drivers.index[0] - lead.index[-1]).total_seconds() / 86400 if len(lead) else np.inf
        if gap <= 3 * step:
            table = pd.concat([lead[drivers.columns], drivers])
    columns, source = {}, {}
    for name in drivers:
        columns[name], source[name] = table[name], name
        for window in windows:
            key = f"{name} · mean of {window}"
            columns[key], source[key] = table[name].rolling(window, min_periods=1).mean(), name
    inputs = pd.DataFrame(columns, index=table.index).iloc[len(table) - len(drivers):]

    days = (inputs.index - pd.Timestamp("2000-01-01")).total_seconds().to_numpy() / 86400
    for cycle in cycles:
        for harmonic in (1, 2):
            angle = 2 * np.pi * harmonic * days / CYCLES[cycle]
            for kind, wave in (("sin", np.sin), ("cos", np.cos)):
                key = f"{cycle} {kind}{harmonic}"
                inputs[key], source[key] = wave(angle), f"Time of {cycle.lower()}"
    return inputs.astype(float), source
