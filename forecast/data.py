"""Read a workbook and turn it into clean history and scenario tables.

Everything that is changed on the way is written to `Workbook.notes`, so the
user can see it. Problems the user has to fix raise `WorkbookError`.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

TIME_NAMES = {"time", "date", "datetime", "timestamp", "datum", "zeit", "zeitstempel"}
MISSING_CODES = (-999.0, -9999.0, 999.0, 9999.0)
UNITS = [  # longest first; matched at the end of a column name
    ("_ug_L", "µg/L"), ("_mg_L", "mg/L"), ("_W_m2", "W/m²"), ("_m3_s", "m³/s"), ("_m_s", "m/s"),
    ("_percent", "%"), ("_pct", "%"), ("_kWh", "kWh"), ("_MWh", "MWh"), ("_hPa", "hPa"),
    ("_EUR", "€"), ("_mm", "mm"), ("_cm", "cm"), ("_km", "km"), ("_kg", "kg"), ("_C", "°C"), ("_m", "m"),
]


class WorkbookError(ValueError):
    """The workbook cannot be used as it is. The message is written for the user."""


@dataclass
class Workbook:
    history: pd.DataFrame
    scenarios: dict[str, pd.DataFrame]
    targets: dict[str, list[str]]  # scenario name -> columns to forecast
    notes: list[str] = field(default_factory=list)
    outliers: dict[str, int] = field(default_factory=dict)


def split_name(column: str) -> tuple[str, str]:
    """'Water_Temperature_C' -> ('Water temperature', '°C')."""
    name, unit = str(column).strip(), ""
    for suffix, symbol in UNITS:
        if name.endswith(suffix) and len(name) > len(suffix):
            name, unit = name[: -len(suffix)], symbol
            break
    words = name.replace("_", " ").split()
    # Keep words that are written in capitals on purpose (pH, NO3, CO2).
    words = [w if i == 0 or sum(c.isupper() for c in w) > 1 else w.lower() for i, w in enumerate(words)]
    label = " ".join(words)
    return (label[:1].upper() + label[1:] if not label.startswith("pH") else label) or str(column), unit


def read_sheets(content: bytes) -> dict[str, pd.DataFrame]:
    try:  # .xlsx files are ZIP archives, old .xls files are not
        engine = "openpyxl" if content[:2] == b"PK" else "xlrd"
        return pd.read_excel(io.BytesIO(content), sheet_name=None, engine=engine)
    except Exception as error:
        raise WorkbookError("This file could not be read as an Excel workbook (.xlsx or .xls).") from error


def parse_dates(values: pd.Series) -> tuple[pd.Series, str | None]:
    """Parse a time column. Returns the dates and a note when the order of day and month was a guess."""
    if pd.api.types.is_datetime64_any_dtype(values):
        return values, None
    if pd.api.types.is_numeric_dtype(values):
        filled = values.dropna()
        if len(filled) and filled.between(1500, 2200).all() and (filled % 1 == 0).all():
            return pd.to_datetime(values.astype("Int64").astype("string"), format="%Y", errors="coerce"), None
        if len(filled) and filled.between(20000, 80000).all():  # Excel day numbers, 1954 to 2119
            return pd.to_datetime(values, unit="D", origin="1899-12-30", errors="coerce"), None
        return pd.Series(pd.NaT, index=values.index), None
    text = values.astype("string").str.strip()
    parts = text.str.extract(r"^(\d{1,2})([./-])(\d{1,2})\2(\d{2,4})")
    note, day_first = None, False
    if parts[0].notna().mean() > 0.5:
        first, second = parts[0].dropna().astype(int), parts[2].dropna().astype(int)
        if first.max() > 12:
            day_first = True
        elif second.max() > 12:
            day_first = False
        else:
            day_first = True
            if not (parts[1].dropna() == ".").all():
                note = "Dates such as 03/04 were read as day/month. Use 2024-04-03 to be certain."
    options = {"dayfirst": True} if day_first else {}
    return pd.to_datetime(text, errors="coerce", format="mixed", **options), note


def _time_column(df: pd.DataFrame) -> str:
    for column in df.columns:
        if str(column).strip().lower() in TIME_NAMES:
            return column
    for column in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[column]):
            return column
    for column in df.columns[:1]:
        if not pd.api.types.is_numeric_dtype(df[column]) and parse_dates(df[column])[0].notna().mean() > 0.8:
            return column
    raise WorkbookError("No date column was found. Name it Date, Time, Datum or Zeit.")


def _to_number(values: pd.Series) -> pd.Series:
    """Numbers stored as text, including German ones such as 1.234,5."""
    if pd.api.types.is_numeric_dtype(values):
        return values.astype(float)
    text = values.astype("string").str.strip()
    if text.str.contains(r"\d,\d", regex=True, na=False).any():
        text = text.str.replace(r"\.(?=\d{3}(\D|$))", "", regex=True).str.replace(",", ".", regex=False)
    return pd.to_numeric(text, errors="coerce").astype(float)


def _tidy(name: str, raw: pd.DataFrame, notes: list[str]) -> pd.DataFrame:
    raw = raw.dropna(how="all").copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    raw = raw.loc[:, [not re.fullmatch(r"Unnamed: \d+", c) or raw[c].notna().any() for c in raw.columns]]
    if raw.empty:
        raise WorkbookError(f"The sheet “{name}” is empty.")
    if raw.columns.duplicated().any():
        raise WorkbookError(f"The sheet “{name}” uses the same column name twice.")
    time = _time_column(raw)
    dates, note = parse_dates(raw[time])
    if note and note not in notes:
        notes.append(note)
    if dates.isna().any():
        notes.append(f"{name}: {int(dates.isna().sum())} rows without a readable date were left out.")
    if dates.notna().sum() == 0:
        raise WorkbookError(f"No readable dates were found in the column “{time}” of “{name}”.")
    if getattr(dates.dt, "tz", None) is not None:
        dates = dates.dt.tz_localize(None)

    table = pd.DataFrame(index=raw.index)
    for column in raw.columns.drop(time):
        numbers = _to_number(raw[column])
        filled = raw[column].notna().sum()
        if filled and numbers.notna().sum() < 0.5 * filled:
            notes.append(f"{name}: “{column}” holds text and was left out.")
            continue
        if filled > numbers.notna().sum():
            notes.append(f"{name}: {int(filled - numbers.notna().sum())} entries in “{column}” are not numbers and count as missing.")
        table[column] = numbers.replace([np.inf, -np.inf], np.nan)
    table.index = pd.DatetimeIndex(dates, name="Date")
    table = table[table.index.notna()].sort_index()
    repeated = int(table.index.duplicated().sum())
    if repeated:
        notes.append(f"{name}: {repeated} repeated dates were averaged.")
        table = table.groupby(level=0).mean()
    return table


def missing_codes(values: pd.Series, codes=MISSING_CODES) -> list[float]:
    """Codes such as -999 that really stand apart from the other values.

    Air pressure can be 999 hPa, so a code only counts when it lies far outside
    the rest of the column.
    """
    found = []
    rest = values[~values.isin(codes)].dropna()
    for code in codes:
        if not (values == code).any():
            continue
        if len(rest) > 3:
            low, high = rest.quantile([0.25, 0.75])
            margin = 5 * max(high - low, 1e-9)
            if low - margin <= code <= high + margin:
                continue
        found.append(float(code))
    return found


def outlier_mask(values: pd.Series, reference: pd.Series, reach: float = 3.0) -> pd.Series:
    low, high = reference.quantile([0.25, 0.75])
    if not high > low:
        return pd.Series(False, index=values.index)
    return (values < low - reach * (high - low)) | (values > high + reach * (high - low))


def prepare(sheets: dict[str, pd.DataFrame], codes=MISSING_CODES, remove_outliers: bool = False) -> Workbook:
    """First sheet = history, every other sheet = one scenario with the target column left empty."""
    names = list(sheets)
    if len(names) < 2:
        raise WorkbookError("The workbook needs at least two sheets: the history first, then one sheet per scenario.")
    notes: list[str] = []
    tables = {name: _tidy(name, sheets[name], notes) for name in names}
    history = tables.pop(names[0])

    for name, table in {names[0]: history, **tables}.items():
        for column in table:
            for code in missing_codes(table[column], codes):
                hits = table[column] == code
                table.loc[hits, column] = np.nan
                notes.append(f"{name}: {int(hits.sum())} values of {code:g} in “{column}” count as missing.")

    outliers = {}
    for column in history:
        mask = outlier_mask(history[column], history[column])
        if mask.any():
            outliers[column] = int(mask.sum())
            if remove_outliers:
                history.loc[mask, column] = np.nan

    usable = [c for c in history if history[c].notna().any()]
    history = history[usable]
    targets, scenarios = {}, {}
    for name, table in tables.items():
        extra = [c for c in table if c not in usable]
        if any(table[c].notna().any() for c in extra):
            notes.append(f"{name}: columns that are not in the history were ignored ({', '.join(extra)}).")
        missing = [c for c in usable if c not in table]
        if missing:
            raise WorkbookError(f"“{name}” has no column {', '.join(missing)}. A scenario needs the same columns as the history.")
        table = table[usable]
        empty = [c for c in usable if table[c].isna().all()]
        if not empty:
            raise WorkbookError(f"“{name}” has no empty column. Leave the column you want to forecast completely empty.")
        if len(empty) == len(usable):
            raise WorkbookError(f"“{name}” has no values at all. Fill in every column except the one to forecast.")
        table = table.copy()
        for column in table.columns.difference(empty):
            gaps = int(table[column].isna().sum())
            if gaps:
                table[column] = table[column].interpolate("time", limit_direction="both")
                notes.append(f"{name}: {gaps} gaps in “{column}” were filled from the values around them.")
        scenarios[name], targets[name] = table, empty
    return Workbook(history, scenarios, targets, notes, outliers)
