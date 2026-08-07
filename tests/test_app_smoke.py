from __future__ import annotations

from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class AppSmokeTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
        self.assertEqual(len(self.app.exception), 0)

    def set_radio(self, label: str, value: str) -> None:
        for widget in self.app.radio:
            if widget.label == label:
                widget.set_value(value).run()
                return
        self.fail(f"Radio control not found: {label}")

    def use_manual_two_parameter_inputs(self) -> None:
        self.set_radio(
            "How should logKow and logKaw be supplied?",
            "Enter values manually",
        )

    def test_all_navigation_pages_render(self):
        for page in (
            "Single chemical",
            "Batch screening",
            "Tissue distribution",
            "Model library",
            "Evidence & datasets",
            "Data connections",
        ):
            self.app.sidebar.radio[0].set_value(page).run()
            self.assertEqual(len(self.app.exception), 0, page)
            self.assertEqual(len(self.app.error), 0, page)

    def test_generic_manual_tissue_distribution_renders(self):
        self.app.sidebar.radio[0].set_value("Tissue distribution").run()
        self.set_radio(
            "How should logKow and logKaw be supplied?",
            "Enter values manually",
        )
        self.app.button[0].click().run()
        self.assertEqual(len(self.app.exception), 0)
        self.assertEqual(len(self.app.error), 0)
        metrics = {metric.label: metric.value for metric in self.app.metric}
        self.assertEqual(metrics["Chemical"], "Entered chemical")
        self.assertEqual(metrics["Input basis"], "User supplied")
    def test_draize_is_not_presented_as_inverse_threshold(self):
        self.app.sidebar.radio[0].set_value("Single chemical").run()
        self.use_manual_two_parameter_inputs()
        self.app.selectbox[0].set_value("Sensory and neuroactivity").run()
        self.app.selectbox[1].set_value("tp_sensory_draize").run()
        self.app.button[0].click().run()
        self.assertEqual(len(self.app.exception), 0)
        self.assertFalse(
            any(
                "Back-transformed threshold" in element.value
                for element in self.app.markdown
            )
        )

    def test_skin_calculation_renders_expected_value(self):
        self.app.sidebar.radio[0].set_value("Single chemical").run()
        self.use_manual_two_parameter_inputs()
        self.app.selectbox[0].set_value("Dermal exposure").run()
        self.app.button[0].click().run()
        self.assertEqual(len(self.app.exception), 0)
        self.assertTrue(
            any(
                "result-card" in element.value and "-4.3100" in element.value
                for element in self.app.markdown
            )
        )


if __name__ == "__main__":
    unittest.main()
