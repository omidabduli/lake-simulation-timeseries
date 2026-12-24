"""Universal Time-Series Forecasting: the interface. The calculations are in forecast/."""
from __future__ import annotations

import asyncio
import hashlib
import html
import io
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from forecast import charts, data, features, pipeline

IN_BROWSER = sys.platform == "emscripten"  # GitHub Pages build: stlite runs this file on Pyodide
EXAMPLE = Path(__file__).with_name("Example") / "Lake_Demo_2000_Rows.xlsx"
REPOSITORY = "https://github.com/omidabduli/lake-simulation-timeseries"
PLAIN = {"displayModeBar": False}
CODES = ", ".join(f"{code:g}" for code in data.MISSING_CODES)

st.set_page_config(page_title="Universal Time-Series Forecasting", page_icon="◔", layout="wide")
st.html(
    """<style>
    @import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,400;6..72,500&family=Inter:wght@400;500;600&display=swap');
    .stApp, .stApp p, .stApp label, .stApp button, .stApp input, .stApp li { font-family: Inter, system-ui, sans-serif; }
    .stApp h1, .stApp h2, .stApp h3 { font-family: Newsreader, Georgia, serif; font-weight: 400; letter-spacing: -.02em; }
    .stApp h1 { font-size: clamp(2.1rem, 4vw, 3.1rem); line-height: 1.08; padding-bottom: .4rem; }
    .block-container { max-width: 1120px; padding-top: 4.5rem; }
    .lead { font-size: 1.12rem; line-height: 1.6; color: #45433d; max-width: 44rem; margin: 0 0 1rem; }
    .lead b { color: #191919; }
    [data-testid="stMetric"] { border-top: 1px solid #191919; padding-top: .7rem; }
    [data-testid="stMetricValue"] { font: 400 2.1rem/1.2 Newsreader, Georgia, serif; }
    [data-testid="stMetricLabel"] * { white-space: normal; }
    </style>"""
)


def number(value: float, sign: bool = False) -> str:
    decimals = 0 if abs(value) >= 1000 else 1 if abs(value) >= 100 else 2 if abs(value) >= 0.1 else 3
    return f"{value:{'+' if sign else ''},.{decimals}f}"


def with_unit(value: float, unit: str, sign: bool = False) -> str:
    return f"{number(value, sign)} {unit}".strip()


def scenario_name(name: str) -> str:
    """'Scenario_Warming' -> 'Warming'."""
    short = re.sub(r"^(scenario|szenario)[\s_:-]+", "", name, flags=re.IGNORECASE)
    return short.replace("_", " ").strip() or name


def use_example() -> None:
    st.session_state["example"] = True


def leave_example() -> None:
    st.session_state["example"] = False


def sidebar():
    with st.sidebar:
        st.markdown("### Time-Series Forecasting")
        upload = st.file_uploader("Your Excel workbook", type=["xlsx", "xls"], on_change=leave_example,
                                  help="First sheet: the past. Every other sheet: one scenario, with the column to forecast left empty.")
        st.button("Use the lake example", on_click=use_example, width="stretch")
        with st.expander("Settings"):
            effort = st.select_slider("Models to compare", ["Quick", "Balanced", "Thorough"], "Balanced")
            windows = st.multiselect("Memory (running means over … rows)", [3, 7, 14, 30, 90], [3, 7],
                                     help="Choose longer ones when the system reacts slowly.")
            cycles = st.multiselect("Repeating patterns", list(features.CYCLES), None, placeholder="Find automatically")
            level = st.select_slider("Forecast range should contain", [0.5, 0.8, 0.9, 0.95], 0.9, format_func=lambda v: f"{v:.0%}")
            codes = st.text_input("Numbers that mean “missing”", CODES,
                                  help="Only used where such a number clearly stands apart from the other values.")
            outliers = st.checkbox("Leave out extreme values", help="More than 3 interquartile ranges away. Off by default: a storm is not an error.")
        st.caption("Your file stays on your computer." if IN_BROWSER else "Running on your own computer.")
        st.markdown(f"[Start page](../) · [Code]({REPOSITORY})" if IN_BROWSER else f"[Code]({REPOSITORY})")
    try:
        numbers = tuple(float(c) for c in codes.replace(";", ",").split(",") if c.strip())
    except ValueError:
        st.sidebar.error("Write the missing-value numbers with commas between them, for example -999, -99.")
        st.stop()
    options = pipeline.Settings(tuple(sorted(windows)), tuple(cycles) or None, effort, level)
    return upload, options, numbers, outliers


def welcome() -> None:
    st.title("What happens if…?")
    st.html('<p class="lead">Give it an Excel file with the past and one or more scenarios for the future. It learns how your '
            "columns move together, fills in the one you left empty, and tells you how far you can trust the answer.</p>")
    left, right, _ = st.columns([1, 1, 2])
    left.button("Try the lake example", type="primary", on_click=use_example, width="stretch", key="try")
    right.download_button("Download the example", EXAMPLE.read_bytes(), "Lake_Example.xlsx", width="stretch")
    st.caption("Your own file goes in the panel on the left. On a phone, open it with the arrows at the top.")
    st.subheader("What the workbook looks like")
    a, b = st.columns(2)
    a.caption("Sheet 1: what was measured")
    a.dataframe(pd.DataFrame({"Date": ["2024-06-21", "2024-06-22"], "Water_Temperature_C": [20.1, 20.4], "Dissolved_Oxygen_mg_L": [8.1, 8.0]}), hide_index=True)
    b.caption("Sheet 2: a scenario, with the column to forecast left empty")
    b.dataframe(pd.DataFrame({"Date": ["2024-06-23", "2024-06-24"], "Water_Temperature_C": [22.0, 22.2], "Dissolved_Oxygen_mg_L": [None, None]}), hide_index=True)


async def trained_model(key: tuple, book: data.Workbook, target: str, ignore: list[str], horizon: int, options):
    """Train once per file, target and settings. Clicking around never trains again."""
    store = st.session_state.setdefault("models", {})
    if key not in store:
        place = st.empty()
        with place.container():
            bar = st.progress(0.0, "Reading the history")
        steps = pipeline.train(book.history, target, ignore, horizon, options)
        while True:
            try:
                share, message = next(steps)
            except StopIteration as finished:
                store[key] = finished.value
                break
            bar.progress(share, f"Comparing models on past data: {message}" if share < 0.85 else message)
            await asyncio.sleep(0.02 if IN_BROWSER else 0)  # lets the page repaint
        place.empty()
        while len(store) > 8:
            store.pop(next(iter(store)))
    return store[key]


@st.cache_data(show_spinner=False, max_entries=8)
def excel_file(table: pd.DataFrame, about: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl", datetime_format="yyyy-mm-dd hh:mm") as writer:
        table.to_excel(writer, sheet_name="Forecast", index=False)
        about.to_excel(writer, sheet_name="About this forecast", index=False)
        writer.sheets["Forecast"].freeze_panes = "B2"
        for sheet, width in (("Forecast", 22), ("About this forecast", 44)):
            for column in writer.sheets[sheet].columns:
                writer.sheets[sheet].column_dimensions[column[0].column_letter].width = width
    return buffer.getvalue()


def what_if(trained, scenario: pd.DataFrame, base, key: str) -> dict[str, float]:
    size = base.effects.abs()
    strongest = [name for name in size.index if name in scenario and size[name] >= 0.02 * size.max()][:3]
    if not strongest:
        return {}
    st.subheader("Change the scenario")
    shifts = {}
    for column, name in zip(st.columns(3), strongest):
        label, unit = data.split_name(name)
        spread = float(trained.history[name].std())
        size = 10 ** float(pd.Series([spread]).apply("log10").round().iloc[0])
        shifts[name] = column.slider(f"{label} ({unit})" if unit else label, -size, size, 0.0, size / 10, key=f"{key}{name}",
                                     format="%+.4g", help="Added to every row of the scenario.")
    return {name: value for name, value in shifts.items() if value}


def show(trained, scenario: pd.DataFrame, name: str, key: str) -> None:
    label, unit = data.split_name(trained.target)
    safe = html.escape(label)
    base = pipeline.forecast(trained, scenario)
    heading = st.container()
    shifts = what_if(trained, scenario, base, key)
    result = pipeline.forecast(trained, scenario, shifts) if shifts else base
    table, scores, level = result.table, trained.scores, trained.settings.level

    with heading:
        change = table.forecast.mean() - table.normal.mean()
        st.title(f"{label}: {scenario_name(name)}")
        direction = "higher" if change > 0 else "lower"
        verdict = (f"about as usual ({with_unit(change, unit, True)})" if abs(change) < scores["mae"] / 2
                   else f"<b>{with_unit(abs(change), unit)} {direction}</b> than normal for these dates")
        reason = ""
        if len(result.effects):
            reason = f" The biggest push comes from <b>{html.escape(data.split_name(result.effects.index[0])[0].lower())}</b>."
        st.html(f'<p class="lead">{safe} averages <b>{with_unit(table.forecast.mean(), unit)}</b>, {verdict}.{reason}</p>')
        a, b, c = st.columns(3)
        a.metric("Lowest value", with_unit(table.forecast.min(), unit), help=f"On {table.forecast.idxmin():%d %B %Y}")
        b.metric("Typical error", f"± {with_unit(scores['mae'], unit)}",
                 help="Average miss on the most recent stretch of your history, which the model had not seen.")
        c.metric("Smaller error than the season alone" if "Year" in trained.cycles else "Smaller error than the average", f"{scores['skill']:.0%}" if scores["skill"] > 0 else "No",
                 help="How much smaller the error is than when you simply forecast the usual value.")
        days = int(result.outside.any(axis=1).sum())
        if days:
            worst = result.outside.sum().sort_values(ascending=False)
            names = ", ".join(f"{data.split_name(c)[0]} ({n})" for c, n in worst[worst > 0].head(3).items())
            st.info(f"On {days} of {len(table)} dates the scenario goes beyond anything measured: {names}. "
                    "There the forecast continues the known pattern, and nobody can check it yet.", icon=":material/explore:")

    view, why, trust, download = st.tabs(["Forecast", "Why", "Can I trust it?", "Download"])
    measured = trained.history[trained.target]
    with view:
        choices = ["Year on year", "Timeline"] if "Year" in trained.cycles else ["Timeline"]
        choice = st.segmented_control("View", choices, default=choices[0], label_visibility="collapsed", key=f"view{key}")
        draw = charts.timeline if choice == "Timeline" else charts.years
        st.plotly_chart(draw(measured, table, level, unit), key=f"main{key}", config=PLAIN)
    with why:
        if len(result.effects):
            st.write("How much each column pushes the average up or down, compared with "
                     + ("the same months in your history." if "Year" in trained.cycles else "your history."))
            st.plotly_chart(charts.effects(result.effects, unit), key=f"why{key}", config=PLAIN)
            st.caption("This shows what the model uses. It is not proof of cause: two columns that always move together share the credit.")
        else:
            st.write("None of the columns made the forecast better than the usual value, so there is nothing to explain.")
    with trust:
        st.write(f"The most recent {len(trained.test)} measurements were hidden from the model. This is what it would have forecast:")
        st.plotly_chart(charts.test(trained.test, level, unit), key=f"test{key}", config=PLAIN)
        st.write(f"The shaded range was built to contain {level:.0%} of the values. It contained **{scores['inside']:.0%}**.")
        race = trained.race.rename(columns={"name": "Model", "rmse": f"Error on past data ({unit})" if unit else "Error on past data"})
        st.dataframe(race.style.format(precision=4), hide_index=True)
        st.caption(f"Used here: {trained.model.name}. A simpler model wins when it is less than 2 % behind. "
                   f"On the hidden part: RMSE {scores['rmse']:.4g}, R² {scores['r2']:.3f}. "
                   "The range covers the model's own error, not mistakes in the scenario you wrote.")
    with download:
        filled = result.drivers.copy()
        for column, source in (("", "forecast"), (" low", "low"), (" high", "high"), (" normal", "normal")):
            filled[trained.target + column] = table[source]
        about = [("Model", trained.model.name), ("Typical error on unseen data", scores["mae"]), ("RMSE on unseen data", scores["rmse"]),
                 ("R² on unseen data", scores["r2"]), ("Forecast range", f"{level:.0%}")]
        about += [(f"Changed by hand: {c}", v) for c, v in shifts.items()]
        filled = filled.reset_index()
        stem = f"{name}_{trained.target}".replace(" ", "_")
        a, b, _ = st.columns([1, 1, 2])
        a.download_button("Excel", excel_file(filled, pd.DataFrame(about, columns=["What", "Value"]).astype(str)), f"{stem}.xlsx",
                          key=f"xlsx{key}", width="stretch", type="primary")
        b.download_button("CSV", filled.to_csv(index=False).encode(), f"{stem}.csv", "text/csv", key=f"csv{key}", width="stretch")
        st.dataframe(filled, hide_index=True, height=320)


async def main() -> None:
    upload, options, codes, outliers = sidebar()
    if st.session_state.get("example"):
        content = EXAMPLE.read_bytes()
    elif upload is not None:
        content = upload.getvalue()
    else:
        welcome()
        return
    try:
        digest = hashlib.sha256(content).hexdigest()
        book_key = (digest, codes, outliers)
        if st.session_state.get("book_key") != book_key:
            st.session_state["book"] = data.prepare(data.read_sheets(content), codes, outliers)
            st.session_state["book_key"] = book_key
        book = st.session_state["book"]
        cases = [(name, target) for name in book.scenarios for target in book.targets[name]]
        case = cases[0]
        if len(cases) > 1:
            case = st.selectbox("Forecast", cases, format_func=lambda c: f"{scenario_name(c[0])}: {data.split_name(c[1])[0]}")
        name, target = case
        scenario, ignore = book.scenarios[name], [t for t in book.targets[name] if t != target]
        key = (*book_key, options, target, tuple(ignore), len(scenario))
        trained = await trained_model(key, book, target, ignore, len(scenario), options)
    except data.WorkbookError as error:
        st.title("This workbook needs a small change")
        st.error(str(error))
        return
    show(trained, scenario, name, hashlib.md5(repr(case).encode() + digest.encode()).hexdigest()[:8])
    if book.notes or book.outliers:
        with st.expander(f"What was noticed in your data ({len(book.notes) + len(book.outliers)})"):
            for note in book.notes:
                st.markdown(f"- {note}")
            for column, count in book.outliers.items():
                st.markdown(f"- {data.split_name(column)[0]}: {count} unusually extreme values, {'left out' if outliers else 'kept'}.")


if IN_BROWSER:
    page = main()  # the browser's event loop already runs; web/entrypoint.py awaits this
else:
    asyncio.run(main())
