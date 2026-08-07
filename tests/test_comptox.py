from __future__ import annotations

import http.client
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from partition_workbench.comptox import (
    ChemicalInputBundle,
    CompToxClient,
    CompToxError,
    HENRY_NAME,
    LOG_KOW_NAME,
    SelectedProperty,
    enrich_table,
    overall_basis,
    select_log_kaw,
    select_log_kow,
)
from partition_workbench.inputs import R_ATM_M3_PER_MOL_K


class CompToxSelectionTests(unittest.TestCase):
    def test_remote_disconnect_is_retried_and_wrapped(self):
        client = CompToxClient(
            "test-credential",
            base_url="https://example.invalid",
            timeout=0.1,
        )
        with patch(
            "partition_workbench.comptox.urllib.request.urlopen",
            side_effect=http.client.RemoteDisconnected(
                "Remote end closed connection without response"
            ),
        ) as request, patch("partition_workbench.comptox.time.sleep"):
            with self.assertRaisesRegex(CompToxError, "connection was interrupted"):
                client.search_exact("benzene")
        self.assertEqual(request.call_count, 3)
    def test_log_kow_prefers_experimental_summary(self):
        summary = [{
            "propName": LOG_KOW_NAME,
            "experimentalMedian": 3.32,
            "experimentalCount": 4,
            "experimentalMin": 2.2,
            "experimentalMax": 3.64,
            "unit": "Log10 unitless",
        }]
        experimental = [
            {"propName": LOG_KOW_NAME, "propValue": value, "sourceName": "Source A"}
            for value in (2.2, 3.0, 3.32, 3.64, 3.64)
        ]
        predicted = [{
            "propName": LOG_KOW_NAME,
            "propValue": 3.5,
            "modelName": "OPERA_LogP",
            "sourceName": "OPERA",
        }]
        selected = select_log_kow(summary, experimental, predicted)
        self.assertEqual(selected.basis, "experimental")
        self.assertEqual(selected.flag, "experimental")
        self.assertAlmostEqual(selected.value, 3.32)
        self.assertEqual(selected.experimental_count, 4)
        self.assertTrue(selected.warnings)

    def test_log_kow_prediction_retains_domain_flag(self):
        predicted = [
            {
                "propName": LOG_KOW_NAME,
                "propValue": 3.6,
                "modelName": "ACD_LogP",
                "sourceName": "ACD",
            },
            {
                "propName": LOG_KOW_NAME,
                "propValue": 3.3,
                "modelName": "OPERA_LogP",
                "sourceName": "OPERA",
                "adConclusionGlobal": "Inside",
                "adReasoning": "Inside training range and good local representation",
            },
        ]
        selected = select_log_kow([], [], predicted)
        self.assertEqual(selected.basis, "predicted")
        self.assertEqual(selected.model, "OPERA_LogP")
        self.assertEqual(selected.flag, "predicted_inside")
        self.assertAlmostEqual(selected.value, 3.3)

    def test_henry_experiment_is_converted_at_reported_temperature(self):
        temperature_c = 25.0
        henry = R_ATM_M3_PER_MOL_K * (temperature_c + 273.15)
        experimental = [{
            "propName": HENRY_NAME,
            "propValue": henry,
            "propUnit": "atm-m3/mole",
            "expDetailsTemperatureC": temperature_c,
            "sourceName": "Experimental source",
        }]
        selected = select_log_kaw(experimental, [], target_temperature_c=25.0)
        self.assertEqual(selected.basis, "experimental")
        self.assertAlmostEqual(selected.value, 0.0, places=12)
        self.assertAlmostEqual(selected.temperature_c, 25.0)

    def test_unusable_experiment_falls_back_to_flagged_prediction(self):
        experimental = [{
            "propName": HENRY_NAME,
            "propValue": 0.001,
            "propUnit": "atm-m3/mole",
            "expDetailsTemperatureC": None,
        }]
        predicted = [{
            "propName": HENRY_NAME,
            "propValue": 0.001,
            "propUnit": "atm-m3/mole",
            "modelName": "OPERA_HL",
            "sourceName": "OPERA",
            "adConclusionGlobal": "Inside",
            "adReasoning": "Poor local representation",
        }]
        selected = select_log_kaw(experimental, predicted, target_temperature_c=25.0)
        self.assertEqual(selected.basis, "predicted")
        self.assertEqual(selected.flag, "predicted_limited")
        self.assertTrue(selected.warnings)

    def test_overall_basis_reports_mixed_inputs(self):
        experimental = SelectedProperty(
            "log_kow", "logKow", 3.0, "experimental", "experimental",
            "Experimental", "Experimental median",
        )
        predicted = SelectedProperty(
            "log_kaw", "logKaw", -2.0, "predicted", "predicted_inside",
            "Predicted — inside applicability domain", "OPERA prediction",
        )
        basis, label = overall_basis(experimental, predicted)
        self.assertEqual(basis, "mixed")
        self.assertEqual(label, "Experimental / Predicted")

    def test_batch_enrichment_preserves_user_supplied_values(self):
        experimental = SelectedProperty(
            "log_kow", "logKow", 3.1, "experimental", "experimental",
            "Experimental", "EPA experimental summary median",
        )
        predicted = SelectedProperty(
            "log_kaw", "logKaw", -2.2, "predicted", "predicted_inside",
            "Predicted — inside applicability domain", "OPERA_HL prediction",
        )
        bundle = ChemicalInputBundle(
            identifier="test",
            identity={"dtxsid": "DTXSID0000001", "preferredName": "Test chemical"},
            log_kow=experimental,
            log_kaw=predicted,
            overall_basis="mixed",
            overall_label="Experimental / Predicted",
            retrieved_at="2026-08-06T00:00:00+00:00",
        )

        class FakeClient:
            def fetch_inputs(self, identifier):
                return bundle

        data = pd.DataFrame({
            "casrn": ["1-11-1", "2-22-2"],
            "log_kow": [float("nan"), 4.4],
            "log_kaw": [float("nan"), -3.3],
        })
        enriched, messages = enrich_table(data, FakeClient())
        self.assertFalse(messages)
        self.assertAlmostEqual(enriched.loc[0, "log_kow"], 3.1)
        self.assertAlmostEqual(enriched.loc[0, "log_kaw"], -2.2)
        self.assertEqual(enriched.loc[0, "log_kow_basis"], "Experimental")
        self.assertEqual(
            enriched.loc[0, "log_kaw_basis"],
            "Predicted — inside applicability domain",
        )
        self.assertAlmostEqual(enriched.loc[1, "log_kow"], 4.4)
        self.assertAlmostEqual(enriched.loc[1, "log_kaw"], -3.3)
        self.assertEqual(enriched.loc[1, "log_kow_basis"], "User supplied")
        self.assertEqual(enriched.loc[1, "log_kaw_basis"], "User supplied")


if __name__ == "__main__":
    unittest.main()
