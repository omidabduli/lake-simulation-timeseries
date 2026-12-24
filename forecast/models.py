"""The competing models. Each one has fit, predict and contributions.

`contributions` splits a prediction into one part per input. The parts and the
constant add up exactly to the prediction.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import xgboost as xgb


class SeasonalAverage:
    """The benchmark: what is normal for this time of year (or the plain average)."""

    name, rank = "Seasonal average", 0

    def __init__(self, seasonal: bool = True):
        self.seasonal = seasonal
        if not seasonal:
            self.name = "Long-term average"

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.mean = float(y.mean())
        if self.seasonal:
            by_day = y.groupby(y.index.dayofyear).mean().reindex(range(1, 367))
            ring = pd.concat([by_day] * 3, ignore_index=True).interpolate(limit_direction="both")
            self.table = ring.rolling(15, center=True, min_periods=1).mean().to_numpy()[366:732]
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if not self.seasonal:
            return np.full(len(X), self.mean)
        return self.table[X.index.dayofyear.to_numpy() - 1]


class Linear:
    """Ridge regression. Keeps following a trend beyond the measured range."""

    name, rank = "Linear", 1

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.mean = X.mean().fillna(0).to_numpy()
        spread = X.std(ddof=0).fillna(0).to_numpy()
        self.scale = np.where(spread > 1e-9, spread, np.inf)  # constant inputs get no weight
        self.constant = float(y.mean())
        Z, target = self._z(X), y.to_numpy() - self.constant
        U, s, Vt = np.linalg.svd(Z, full_matrices=False)
        projected, n = U.T @ target, len(y)
        best = np.inf
        for penalty in np.logspace(-3, 4, 29):  # generalised cross-validation, in closed form
            shrink = s**2 / (s**2 + penalty)
            error = np.sum((target - U @ (shrink * projected)) ** 2) / n / (1 - shrink.sum() / n - 1 / n) ** 2
            if error < best:
                best, self.penalty = error, float(penalty)
                self.weights = Vt.T @ (s / (s**2 + penalty) * projected)
        return self

    def _z(self, X: pd.DataFrame) -> np.ndarray:
        return np.nan_to_num((X.to_numpy() - self.mean) / self.scale)  # a missing input counts as average

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.constant + self._z(X) @ self.weights

    def contributions(self, X: pd.DataFrame) -> tuple[np.ndarray, float]:
        return self._z(X) * self.weights, self.constant


class Trees:
    """Gradient-boosted trees (XGBoost). Finds curves and combinations, but goes flat outside the measured range."""

    name, rank = "Boosted trees", 3

    def __init__(self, depth: int = 3, rounds: int = 300, rate: float = 0.05):
        self.depth, self.rounds, self.rate = depth, rounds, rate

    def fit(self, X: pd.DataFrame, y: pd.Series):
        settings = dict(
            objective="reg:squarederror", tree_method="hist", max_bin=128, max_depth=self.depth, eta=self.rate,
            subsample=0.8, colsample_bytree=0.8, min_child_weight=5, reg_lambda=1.0, seed=42, nthread=2,
            base_score=float(y.mean()),
        )
        self.booster = xgb.train(settings, xgb.DMatrix(X.to_numpy(), label=y.to_numpy()), self.rounds)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(xgb.DMatrix(X.to_numpy())).astype(float)

    def contributions(self, X: pd.DataFrame) -> tuple[np.ndarray, float]:
        parts = self.booster.predict(xgb.DMatrix(X.to_numpy()), pred_contribs=True)  # exact TreeSHAP values
        return parts[:, :-1].astype(float), float(parts[0, -1])


class Combined:
    """Linear for the main direction, trees for what the straight line misses."""

    name, rank = "Linear + trees", 2

    def __init__(self, depth: int = 3, rounds: int = 150, rate: float = 0.05):
        self.line, self.trees = Linear(), Trees(depth, rounds, rate)
        self.depth, self.rounds = depth, rounds

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.line.fit(X, y)
        self.trees.fit(X, y - self.line.predict(X))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.line.predict(X) + self.trees.predict(X)

    def contributions(self, X: pd.DataFrame) -> tuple[np.ndarray, float]:
        (a, constant_a), (b, constant_b) = self.line.contributions(X), self.trees.contributions(X)
        return a + b, constant_a + constant_b


def candidates(effort: str = "Balanced") -> list:
    """Factories, simplest model first."""
    options = {
        "Quick": ([(2, 150)], [(4, 300)]),
        "Balanced": ([(2, 100), (3, 200)], [(2, 400), (4, 300), (6, 300)]),
        "Thorough": ([(2, 100), (2, 300), (3, 200), (5, 200)], [(2, 400), (3, 400), (4, 300), (4, 600), (6, 300), (8, 400)]),
    }
    combined, trees = options[effort]
    return ([Linear] + [lambda d=d, r=r: Combined(d, r) for d, r in combined] + [lambda d=d, r=r: Trees(d, r) for d, r in trees])
