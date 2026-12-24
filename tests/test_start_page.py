import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import export_demo  # noqa: E402
from forecast import pipeline  # noqa: E402


class StartPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trained = export_demo.train()
        cls.demo = json.loads((ROOT / "web/demo.json").read_text(encoding="utf-8"))

    def test_published_numbers_are_up_to_date(self):
        fresh = json.loads(json.dumps(export_demo.export(self.trained)))
        np.testing.assert_allclose(fresh["forecast"], self.demo["forecast"], atol=0.002)
        for name, error in fresh["race"].items():
            self.assertAlmostEqual(error, self.demo["race"][name], delta=0.004, msg=name)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_browser_and_python_agree(self):
        history = self.trained.history
        year = history[history.index.year == self.demo["year"]].copy()
        day = np.arange(len(year))
        changes = {"Water_Temperature_C": 5 * np.exp(-(((day - 200) / 30) ** 2)), "Chlorophyll_a_ug_L": np.full(len(day), 1.5),
                   "Wind_Speed_m_s": np.sin(day / 9)}
        for name, change in changes.items():
            year[name] += change
        expected = pipeline.forecast(self.trained, year).table.forecast
        script = ("import {oxygen,daysBelow} from './web/model.js';import fs from 'node:fs';"
                  "const [d,c]=JSON.parse(fs.readFileSync(0));const o=oxygen(d,c);console.log(JSON.stringify([o,daysBelow([8,8,20],8,.2)]))")
        run = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, text=True, capture_output=True, check=True,
                             input=json.dumps([self.demo, {k: v.tolist() for k, v in changes.items()}]))
        browser, below = json.loads(run.stdout)
        np.testing.assert_allclose(browser, expected, atol=0.002)
        self.assertAlmostEqual(below, 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
