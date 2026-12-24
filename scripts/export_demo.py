#!/usr/bin/env python3
"""Train on the example workbook and write web/demo.json for the start page.

The start page changes the drivers of one measured year. The winning model for
the example is linear, so its forecast changes by a weighted sum of the change
and its running means. Only those weights are needed in the browser.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecast import data, models, pipeline  # noqa: E402

YEAR, TARGET = 2023, "Dissolved_Oxygen_mg_L"
DRIVERS = ("Water_Temperature_C", "Chlorophyll_a_ug_L", "Wind_Speed_m_s")


def train() -> pipeline.Trained:
    book = data.prepare(data.read_sheets((ROOT / "Example/Lake_Demo_2000_Rows.xlsx").read_bytes()))
    return pipeline.run(pipeline.train(book.history, TARGET))


def export(trained: pipeline.Trained) -> dict:
    if not isinstance(trained.model, models.Linear):
        sys.exit("The start page can only show a linear model, and another model won.")
    history, windows = trained.history, trained.settings.windows
    year = history[history.index.year == YEAR]
    names = list(trained.source)
    slope = trained.model.weights / trained.model.scale
    drivers = {}
    for name in DRIVERS:
        label, unit = data.split_name(name)
        keys = [name] + [f"{name} · mean of {w}" for w in windows]
        drivers[name] = dict(
            label=label, unit=unit, values=[round(float(v), 3) for v in year[name]],
            weights=[float(slope[names.index(k)]) for k in keys],
            lowest=float(history[name].min()), highest=float(history[name].max()),
        )
    past = {str(y): [round(float(v), 2) for v in part[TARGET].rolling(7, center=True, min_periods=1).mean()]
            for y, part in history.groupby(history.index.year) if y <= YEAR}
    return dict(
        year=YEAR, windows=list(windows), drivers=drivers, past=past,
        forecast=[round(float(v), 4) for v in pipeline.forecast(trained, year).table.forecast],
        race={row["name"]: round(row["rmse"], 4) for row in trained.race.to_dict("records")},
        test={k: round(v, 4) for k, v in trained.scores.items()} | {"days": len(trained.test), "level": trained.settings.level},
    )


if __name__ == "__main__":
    target = ROOT / "web" / "demo.json"
    target.write_text(json.dumps(export(train()), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {target.relative_to(ROOT)} ({target.stat().st_size / 1024:.0f} KiB)")
