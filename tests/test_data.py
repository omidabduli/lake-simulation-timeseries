import io
import unittest

import numpy as np
import pandas as pd

from forecast import data


def sheets(history, scenario):
    return {"History": pd.DataFrame(history), "Hot year": pd.DataFrame(scenario)}


GOOD = dict(Date=pd.date_range("2024-01-01", periods=6), a=[1.0, 2, 3, 4, 5, 6], y=[2.0, 4, 6, 8, 10, 12])
NEXT = dict(Date=pd.date_range("2024-01-07", periods=3), a=[7.0, 8, 9], y=[None] * 3)


class DateTests(unittest.TestCase):
    def read(self, *values):
        dates, note = data.parse_dates(pd.Series(values))
        return [str(d.date()) if pd.notna(d) else None for d in dates], note

    def test_german_dates_are_day_first(self):
        self.assertEqual(self.read("01.02.2024", "02.02.2024")[0], ["2024-02-01", "2024-02-02"])
        self.assertEqual(self.read("11.02.2024", "13.02.2024")[0], ["2024-02-11", "2024-02-13"])

    def test_american_dates_are_recognised_by_the_day(self):
        self.assertEqual(self.read("02/01/2024", "02/13/2024")[0], ["2024-02-01", "2024-02-13"])

    def test_a_guess_is_reported(self):
        self.assertIsNotNone(self.read("03/04/2024", "04/04/2024")[1])
        self.assertIsNone(self.read("2024-04-03", "2024-04-04")[1])

    def test_years_and_excel_numbers(self):
        self.assertEqual(self.read(1999, 2000)[0], ["1999-01-01", "2000-01-01"])
        self.assertEqual(self.read(45292, 45293)[0], ["2024-01-01", "2024-01-02"])


class PrepareTests(unittest.TestCase):
    def test_finds_the_empty_column(self):
        book = data.prepare(sheets(GOOD, NEXT))
        self.assertEqual(book.targets, {"Hot year": ["y"]})
        self.assertEqual(book.notes, [])

    def test_two_empty_columns_give_two_targets(self):
        book = data.prepare(sheets({**GOOD, "z": range(6)}, {**NEXT, "z": [None] * 3}))
        self.assertEqual(book.targets["Hot year"], ["y", "z"])

    def test_999_is_only_missing_when_it_stands_apart(self):
        pressure = pd.Series([1001.0, 999, 1003, 998, 1005, 1002])
        self.assertEqual(data.missing_codes(pressure), [])
        self.assertEqual(data.missing_codes(pd.Series([12.0, 999, 13, 11, 14, 12])), [999.0])
        self.assertEqual(data.missing_codes(pd.Series([12.0, -999, 13, 11, 14, 12])), [-999.0])
        self.assertEqual(data.missing_codes(pd.Series([12.0, -999, 13, 11, 14, 12]), codes=()), [])

    def test_text_columns_are_left_out_and_reported(self):
        book = data.prepare(sheets({**GOOD, "station": list("abcdef")}, {**NEXT, "station": list("abc")}))
        self.assertNotIn("station", book.history)
        self.assertTrue(any("station" in note for note in book.notes))

    def test_german_numbers(self):
        numbers = data._to_number(pd.Series(["1.234,5", "12,25", "-3"]))
        self.assertEqual(numbers.tolist(), [1234.5, 12.25, -3.0])

    def test_repeated_dates_are_averaged(self):
        twice = {**GOOD, "Date": [GOOD["Date"][0], *GOOD["Date"][:5]]}
        book = data.prepare(sheets(twice, NEXT))
        self.assertTrue(book.history.index.is_unique)
        self.assertEqual(book.history.y.iloc[0], 3.0)

    def test_gaps_in_a_scenario_are_filled_and_reported(self):
        book = data.prepare(sheets(GOOD, {**NEXT, "a": [7.0, None, 9.0]}))
        self.assertEqual(book.scenarios["Hot year"].a.tolist(), [7.0, 8.0, 9.0])
        self.assertTrue(any("gaps" in note for note in book.notes))

    def test_errors_explain_what_to_do(self):
        cases = [
            ({"History": pd.DataFrame(GOOD)}, "at least two sheets"),
            (sheets(GOOD, {**NEXT, "y": [1, 2, 3]}), "no empty column"),
            (sheets({**GOOD, "b": range(6)}, NEXT), "no column b"),
            (sheets({"x": [1, 2], "y": [1, 2]}, NEXT), "No date column"),
        ]
        for book, message in cases:
            with self.subTest(message), self.assertRaisesRegex(data.WorkbookError, message):
                data.prepare(book)

    def test_not_a_workbook(self):
        with self.assertRaises(data.WorkbookError):
            data.read_sheets(b"hello")

    def test_round_trip_through_excel(self):
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            for name, table in sheets(GOOD, NEXT).items():
                table.to_excel(writer, sheet_name=name, index=False)
        book = data.prepare(data.read_sheets(buffer.getvalue()))
        self.assertEqual(book.targets, {"Hot year": ["y"]})
        self.assertTrue(np.allclose(book.history.a, GOOD["a"]))


class NameTests(unittest.TestCase):
    def test_labels_and_units(self):
        self.assertEqual(data.split_name("Water_Temperature_C"), ("Water temperature", "°C"))
        self.assertEqual(data.split_name("Wind_Speed_m_s"), ("Wind speed", "m/s"))
        self.assertEqual(data.split_name("pH"), ("pH", ""))
        self.assertEqual(data.split_name("Sales"), ("Sales", ""))


if __name__ == "__main__":
    unittest.main()
