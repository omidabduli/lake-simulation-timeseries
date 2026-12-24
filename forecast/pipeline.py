"""Compare the models on past years, test the winner, forecast the scenarios.

1. The history is cut into windows as long as the scenario. Every model is
   trained on what came before a window and has to forecast the window.
2. The model with the smallest error wins. A simpler model wins a near tie.
3. The most recent window takes no part in that choice. It is the final test,
   and the score shown to the user comes from it alone.
4. The winner is trained again on all measurements and forecasts the scenarios.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import features, models
from .data import WorkbookError

NEAR_TIE = 1.02  # a simpler model may be up to 2 % worse
MIN_ROWS = 40


@dataclass(frozen=True)
class Settings:
    windows: tuple[int, ...] = (3, 7)
    cycles: tuple[str, ...] | None = None  # None: decide from the history
    effort: str = "Balanced"
    level: float = 0.9


@dataclass
class Trained:
    target: str
    drivers: list[str]
    settings: Settings
    cycles: tuple[str, ...]
    history: pd.DataFrame
    model: object
    normal: models.SeasonalAverage
    race: pd.DataFrame  # one row per model type: rmse on the selection windows
    test: pd.DataFrame  # measured, forecast, normal, low, high on the final window
    scores: dict[str, float]
    margin: float  # half width of the forecast band
    source: dict[str, str] = field(default_factory=dict)


@dataclass
class Forecast:
    table: pd.DataFrame  # forecast, low, high, normal
    outside: pd.DataFrame  # True where a driver is outside the measured range
    effects: pd.Series  # average push of each driver compared with normal
    drivers: pd.DataFrame


def rmse(a, b) -> float:
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def band(errors: np.ndarray, level: float) -> float:
    """Split-conformal margin: this share of past forecast errors was smaller."""
    size = np.sort(np.abs(errors))
    return float(size[min(len(size) - 1, int(np.ceil((len(size) + 1) * level)) - 1)])


def cut_windows(n: int, horizon: int) -> list[tuple[int, int]]:
    """Up to four (start, end) windows, oldest first. The last one is the final test."""
    size = int(np.clip(horizon, 5, n // 5))
    return [(n - k * size, n - (k - 1) * size) for k in range(4, 0, -1)]


def train(history: pd.DataFrame, target: str, ignore=(), horizon: int = 365, settings: Settings = Settings()):
    """A generator: yields (share done, message) and returns a Trained object."""
    drivers = [c for c in history if c != target and c not in ignore]
    if not drivers:
        raise WorkbookError("There is no other column to forecast from.")
    known = history[history[target].notna()]  # gaps in the target are left out, never filled
    if len(known) < MIN_ROWS:
        raise WorkbookError(f"“{target}” has {len(known)} measurements. At least {MIN_ROWS} are needed.")
    if known[target].std() < 1e-9:
        raise WorkbookError(f"“{target}” never changes in the history, so there is nothing to learn.")
    cycles = features.default_cycles(history.index) if settings.cycles is None else settings.cycles
    everything, source = features.build(history[drivers], settings.windows, cycles)
    X, y = everything.loc[known.index], known[target]

    windows = cut_windows(len(y), horizon)
    factories = models.candidates(settings.effort)
    seasonal = lambda: models.SeasonalAverage("Year" in cycles)  # noqa: E731
    runs, total = [], (len(factories) + 1) * 3 + 3
    done = 0
    for factory in [seasonal, *factories]:
        errors = []
        for start, end in windows[:-1]:
            model = factory().fit(X.iloc[:start], y.iloc[:start])
            errors.append(y.iloc[start:end].to_numpy() - model.predict(X.iloc[start:end]))
            done += 1
            yield done / total, model.name
        runs.append(dict(name=model.name, rank=model.rank, factory=factory, errors=np.concatenate(errors),
                         rmse=float(np.mean([rmse(e, 0) for e in errors]))))

    best = min(run["rmse"] for run in runs)
    winner = min((r for r in runs if r["rmse"] <= NEAR_TIE * best), key=lambda r: (r["rank"], r["rmse"]))
    race = pd.DataFrame(runs).sort_values("rmse").drop_duplicates("name")[["name", "rmse"]].reset_index(drop=True)

    start, end = windows[-1]
    yield (done + 1) / total, "Final test"
    tested = winner["factory"]().fit(X.iloc[:start], y.iloc[:start])
    normal = seasonal().fit(X.iloc[:start], y.iloc[:start])
    margin = band(winner["errors"], settings.level)
    test = pd.DataFrame({"measured": y.iloc[start:end], "forecast": tested.predict(X.iloc[start:end]),
                         "normal": normal.predict(X.iloc[start:end])})
    test["low"], test["high"] = test.forecast - margin, test.forecast + margin
    error, spread = test.measured - test.forecast, test.measured - test.measured.mean()
    plain = rmse(test.measured, test.normal)
    scores = dict(
        rmse=rmse(error, 0), mae=float(error.abs().mean()), bias=float(-error.mean()), normal_rmse=plain,
        r2=float(1 - (error**2).sum() / (spread**2).sum()) if (spread**2).sum() > 0 else float("nan"),
        skill=1 - rmse(error, 0) / plain if plain > 0 else 0.0,
        inside=float(((test.measured >= test.low) & (test.measured <= test.high)).mean()),
    )

    yield (done + 2) / total, "Training on all measurements"
    final = winner["factory"]().fit(X, y)
    margin = band(np.concatenate([winner["errors"], error.to_numpy()]), settings.level)
    yield 1.0, "Ready"
    return Trained(target, drivers, settings, cycles, history, final, seasonal().fit(X, y), race, test, scores, margin, source)


def run(steps):
    """Run the training generator to the end, without showing progress."""
    while True:
        try:
            next(steps)
        except StopIteration as finished:
            return finished.value


def _parts(trained: Trained, X: pd.DataFrame) -> pd.DataFrame:
    """Contribution of each driver. Running means belong to the driver they were made from."""
    values, _ = trained.model.contributions(X)
    return pd.DataFrame(values, index=X.index, columns=X.columns).T.groupby(trained.source, sort=False).sum().T


def forecast(trained: Trained, scenario: pd.DataFrame, shifts: dict[str, float] | None = None) -> Forecast:
    """Forecast one scenario. `shifts` adds a constant to a driver, for example water +2 °C."""
    history, settings = trained.history, trained.settings
    drivers = scenario[trained.drivers].copy()
    for name, amount in (shifts or {}).items():
        drivers[name] += amount
    X, _ = features.build(drivers, settings.windows, trained.cycles, before=history)
    past, _ = features.build(history[trained.drivers], settings.windows, trained.cycles)

    table = pd.DataFrame(index=drivers.index)
    normal = trained.normal.predict(X)
    outside = (drivers > history[trained.drivers].max()) | (drivers < history[trained.drivers].min())
    if isinstance(trained.model, models.SeasonalAverage):  # no driver helped, so nothing to explain
        table["forecast"], effects = normal, pd.Series(dtype=float)
    else:
        table["forecast"] = trained.model.predict(X)
        then = _parts(trained, past[history[trained.target].notna()])
        if "Year" in trained.cycles:  # compare each day with the same time in other years
            month = then.groupby(then.index.month).mean()
            then = month.reindex(X.index.month).fillna(month.mean())
        effects = _parts(trained, X).mean() - then.mean()
        effects = effects.reindex(effects.abs().sort_values(ascending=False).index)
    table["low"], table["high"] = table.forecast - trained.margin, table.forecast + trained.margin
    table["normal"] = normal
    return Forecast(table, outside, effects, drivers)
