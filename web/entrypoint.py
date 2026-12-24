"""Starts app.py in the browser (stlite on Pyodide).

Pyodide's event loop is already running, so app.py cannot start its own. It
leaves the coroutine in `page`, and stlite allows the top-level await below.
"""
import runpy
from pathlib import Path

app = runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")
await app["page"]
