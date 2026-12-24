import unittest

import numpy as np
import pandas as pd

from forecast import data, features, models, pipeline

QUICK = pipeline.Settings(effort="Quick")


def lake(days=1500, seed=1, noise=0.1, start="2018-01-01"):
    """A made-up lake whose rule is known: oxygen = 14 - 0.25 * water temperature + 0.1 * wind."""
    rng = np.random.default_rng(seed)
    index = pd.date_range(start, periods=days, name="Date")
    water = 12 - 8 * np.cos(2 * np.pi * index.dayofyear.to_numpy() / 365.25) + rng.normal(0, 1, days)
    wind = rng.gamma(4, 0.7, days)
    oxygen = 14 - 0.25 * water + 0.1 * wind + rng.normal(0, noise, days)
    return pd.DataFrame(dict(water=water, wind=wind, oxygen=oxygen), index=index)


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        table = lake(1865)
        cls.history, cls.future = table.iloc[:1500], table.iloc[1500:]
        cls.trained = pipeline.run(pipeline.train(cls.history, "oxygen", settings=QUICK))

    def test_reaches_the_noise_floor_on_unseen_days(self):
        result = pipeline.forecast(self.trained, self.future.assign(oxygen=np.nan))
        self.assertLess(pipeline.rmse(result.table.forecast, self.future.oxygen), 0.11)

    def test_band_holds_about_the_promised_share(self):
        table = pipeline.forecast(self.trained, self.future.assign(oxygen=np.nan)).table
        share = ((self.future.oxygen >= table.low) & (self.future.oxygen <= table.high)).mean()
        self.assertGreater(share, 0.85)
        self.assertLess(share, 0.95)

    def test_follows_the_rule_beyond_the_measured_range(self):
        cold = pipeline.forecast(self.trained, self.future).table.forecast
        hot = pipeline.forecast(self.trained, self.future, {"water": 10.0})
        self.assertAlmostEqual(float((hot.table.forecast - cold).mean()), -2.5, delta=0.15)
        self.assertGreater(hot.outside.water.sum(), 50)

    def test_effects_explain_the_whole_change(self):
        base = pipeline.forecast(self.trained, self.future)
        hot = pipeline.forecast(self.trained, self.future, {"water": 2.0})
        change = hot.table.forecast.mean() - base.table.forecast.mean()
        self.assertAlmostEqual(hot.effects.sum() - base.effects.sum(), change, places=6)
        self.assertEqual(hot.effects.index[0], "water")

    def test_same_input_same_result(self):
        again = pipeline.run(pipeline.train(self.history, "oxygen", settings=QUICK))
        a, b = pipeline.forecast(self.trained, self.future).table, pipeline.forecast(again, self.future).table
        np.testing.assert_array_equal(a.to_numpy(), b.to_numpy())

    def test_final_test_never_influences_the_choice(self):
        spoiled = self.history.copy()
        spoiled.iloc[-300:, spoiled.columns.get_loc("oxygen")] = 99.0
        horizon = 300
        a = pipeline.run(pipeline.train(self.history, "oxygen", horizon=horizon, settings=QUICK))
        b = pipeline.run(pipeline.train(spoiled, "oxygen", horizon=horizon, settings=QUICK))
        pd.testing.assert_frame_equal(a.race, b.race)

    def test_gaps_in_the_target_are_not_filled(self):
        gap = self.history.copy()
        gap.iloc[200:500, gap.columns.get_loc("oxygen")] = np.nan
        trained = pipeline.run(pipeline.train(gap, "oxygen", settings=QUICK))
        self.assertLess(trained.scores["rmse"], 0.12)

    def test_curved_rules_are_given_to_the_trees(self):
        rng = np.random.default_rng(3)
        a, b = rng.uniform(-3, 3, 900), rng.uniform(-3, 3, 900)
        table = pd.DataFrame(dict(a=a, b=b, y=np.sin(2 * a) * b + rng.normal(0, 0.1, 900)),
                             index=pd.date_range("2020-01-01", periods=900, freq="h", name="Date"))
        trained = pipeline.run(pipeline.train(table, "y", horizon=100, settings=QUICK))
        self.assertNotIsInstance(trained.model, models.Linear)
        line = trained.race.set_index("name").rmse["Linear"]
        self.assertLess(trained.scores["rmse"], 0.7 * line)

    def test_useless_drivers_lose_against_the_average(self):
        rng = np.random.default_rng(5)
        table = pd.DataFrame(rng.normal(size=(300, 3)), columns=["a", "b", "y"],
                             index=pd.date_range("2020-01-01", periods=300, freq="h", name="Date"))
        trained = pipeline.run(pipeline.train(table, "y", horizon=50, settings=QUICK))
        self.assertIsInstance(trained.model, models.SeasonalAverage)
        self.assertEqual(len(pipeline.forecast(trained, table.tail(50)).effects), 0)

    def test_short_history_and_missing_drivers(self):
        table = lake(60).assign(oxygen=lambda t: t.oxygen)
        table.iloc[5:9, 0] = np.nan
        trained = pipeline.run(pipeline.train(table, "oxygen", horizon=30, settings=QUICK))
        self.assertTrue(np.isfinite(pipeline.forecast(trained, table.tail(10)).table.to_numpy()).all())
        with self.assertRaises(data.WorkbookError):
            pipeline.run(pipeline.train(lake(20), "oxygen"))


class ModelTests(unittest.TestCase):
    def test_contributions_add_up(self):
        X, _ = features.build(lake(400)[["water", "wind"]])
        y = lake(400).oxygen
        for model in (models.Linear(), models.Trees(3, 50), models.Combined(2, 50)):
            with self.subTest(model.name):
                model.fit(X, y)
                parts, constant = model.contributions(X)
                np.testing.assert_allclose(parts.sum(1) + constant, model.predict(X), atol=1e-3)


class FeatureTests(unittest.TestCase):
    def test_running_means_continue_from_the_history(self):
        table = lake(100)[["water"]]
        whole, _ = features.build(table)
        part, _ = features.build(table.iloc[60:], before=table.iloc[:60])
        pd.testing.assert_frame_equal(whole.iloc[60:], part, check_freq=False)

    def test_running_means_restart_after_a_long_gap(self):
        table = lake(100)[["water"]]
        part, _ = features.build(table.iloc[60:], before=table.iloc[:20])
        self.assertEqual(part.iloc[0]["water · mean of 7"], table.water.iloc[60])

    def test_no_input_looks_into_the_future(self):
        table = lake(100)[["water", "wind"]]
        changed = table.copy()
        changed.iloc[50:] = 1e6
        a, b = features.build(table)[0], features.build(changed)[0]
        pd.testing.assert_frame_equal(a.iloc[:50], b.iloc[:50])

    def test_year_cycle_needs_more_than_a_year(self):
        self.assertEqual(features.default_cycles(lake(300).index), ())
        self.assertEqual(features.default_cycles(lake(800).index), ("Year",))


if __name__ == "__main__":
    unittest.main()
