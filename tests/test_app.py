import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


class AppTests(unittest.TestCase):
    def test_example_from_start_to_what_if(self):
        app = AppTest.from_file(APP, default_timeout=120).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "What happens if…?")
        app.select_slider[0].set_value("Quick").run()
        app.button(key="try").click().run()
        self.assertFalse(app.exception)
        self.assertIn("Dissolved oxygen", app.title[0].value)
        models = list(app.session_state["models"].values())
        water = next(s for s in app.slider if s.label.startswith("Water temperature"))
        water.set_value(water.max).run()
        self.assertFalse(app.exception)
        self.assertIs(list(app.session_state["models"].values())[0], models[0], "moving a slider must not train again")


if __name__ == "__main__":
    unittest.main()
