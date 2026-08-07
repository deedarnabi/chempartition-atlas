from __future__ import annotations

from pathlib import Path
import sys
import unittest

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from partition_workbench.models import evaluate_model, evaluate_table, load_registry


class ResponseSemanticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = {
            model["id"]: model for model in load_registry()["models"]
        }

    def test_inverse_threshold_is_back_transformed(self):
        model = self.models["tp_sensory_eit"]
        result = evaluate_model(model, {"log_kow": 3.0, "log_kaw": -2.0})
        self.assertIn("native_value", result)

    def test_draize_response_is_not_inverted(self):
        model = self.models["tp_sensory_draize"]
        result = evaluate_model(model, {"log_kow": 3.0, "log_kaw": -2.0})
        self.assertEqual(model["output_type"], "log_only")
        self.assertNotIn("native_value", result)
        output = evaluate_table(
            pd.DataFrame({"log_kow": [3.0], "log_kaw": [-2.0]}), [model]
        )
        self.assertEqual(list(output.columns), ["log_kow", "log_kaw", "log_Draize_ratio"])


if __name__ == "__main__":
    unittest.main()

