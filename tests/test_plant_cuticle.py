"""Plant cuticle equation and Streamlit checks. No external service is contacted."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from partition_workbench.comptox import ChemicalInputBundle, SelectedProperty
from partition_workbench.cuticle import add_cuticle_metadata, is_cuticle, range_check
from partition_workbench.imports import ambiguous_partition_headers
from partition_workbench.inputs import henry_to_log_kaw
from partition_workbench.models import (
    compatible_models, evaluate_model, evaluate_table, load_registry, reference_for,
)


MODELS = {m["id"]: m for m in load_registry()["models"] if is_cuticle(m)}
SAMPLE = pd.read_csv(ROOT / "sample_data/plant_cuticle_example.csv")
EXPECTED = {
    "log_Kcw_PM": 2.865509466473312, "log_Kca_PM": 4.992795649455022,
    "log_Kcw_ASM": 3.2495609017577736, "log_Kca_ASM": 5.251215959953551,
}


class PlantCuticleTests(unittest.TestCase):
    def test_preview_metadata_separate_from_published(self):
        manifest = json.loads((ROOT / "evidence/dataset_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(MODELS), 4)
        self.assertEqual(manifest["research_preview"]["model_registry_version"], load_registry()["release"])
        self.assertEqual(MODELS["tp_cuticle_air"]["held_out"]["rmse"], 0.8825)
        self.assertEqual(MODELS["ab_cuticle_air"]["held_out"]["rmse"], 0.2051)
        self.assertEqual(set(MODELS), set(manifest["research_preview"]["models"]))
        self.assertFalse(manifest["research_preview"]["row_data_redistributed"])
        self.assertEqual({m["result_column"] for m in MODELS.values()}, set(EXPECTED))
        for model in MODELS.values():
            self.assertEqual(model["status"], "research_preview")
            self.assertFalse(reference_for(model).get("doi"))
            self.assertEqual(set(model["coefficients"]), set(model["required_inputs"]))
            self.assertEqual(set(model["input_bounds"]), set(model["required_inputs"]))
            held = model["held_out"]
            self.assertEqual(model["n"], held["training_n"] + held["test_n"])
            self.assertEqual(model["direction"], "cuticle / " + model["id"].split("_")[-1])

    def test_naphthalene_single_batch_and_export_agree(self):
        result = evaluate_table(SAMPLE, MODELS.values())
        export = add_cuticle_metadata(result, MODELS.values())
        self.assertTrue(set(EXPECTED).issubset(export))
        for model in MODELS.values():
            key = model["result_column"]
            single = evaluate_model(model, SAMPLE.iloc[0])["estimate"]
            self.assertAlmostEqual(single, EXPECTED[key], places=12)
            self.assertEqual(single, export.loc[0, key])
            self.assertEqual(export.loc[0, key + "_range_flag"], "Within individual input ranges")

    def test_only_required_inputs_and_partial_descriptor_support(self):
        for inputs, expected in [(list("ESBV"), "ab_cuticle_water"), (list("ESABL"), "ab_cuticle_air")]:
            matches = [m["id"] for m in compatible_models(inputs) if is_cuticle(m)]
            self.assertEqual(matches, [expected])
            model = MODELS[expected]
            result = evaluate_model(model, SAMPLE[inputs].iloc[0])
            self.assertAlmostEqual(result["estimate"], EXPECTED[model["result_column"]], places=12)
        self.assertFalse(any(is_cuticle(m) for m in compatible_models(["log_kow"])))

    def test_export_handles_invalid_inputs_and_preserves_input_flags(self):
        data = pd.concat([SAMPLE] * 4, ignore_index=True)
        data["log_kow_basis"] = "Example"
        data.loc[1, "log_kaw"] = float("nan")
        data.loc[2, "L"] = float("inf")
        data.loc[3, "log_kow"] = 9.5
        export = add_cuticle_metadata(evaluate_table(data, MODELS.values()), MODELS.values())
        for key in ("log_Kcw_PM", "log_Kca_PM"):
            self.assertTrue(pd.isna(export.loc[1, key]))
            self.assertIn("log_kaw", export.loc[1, key + "_range_flag"])
            self.assertIn("Outside", export.loc[3, key + "_range_flag"])
        self.assertTrue(pd.isna(export.loc[2, "log_Kca_ASM"]))
        self.assertAlmostEqual(export.loc[2, "log_Kcw_ASM"], EXPECTED["log_Kcw_ASM"], places=12)
        self.assertEqual(export["log_kow_basis"].tolist(), ["Example"] * 4)
        self.assertTrue(ambiguous_partition_headers(["Dimensionless Henry constant"]))
        self.assertFalse(ambiguous_partition_headers(["log_Kaw", "log_Kow"]))
        self.assertIn("invalid", range_check(MODELS["ab_cuticle_water"], {}))


class PlantCuticleUITests(unittest.TestCase):
    def setUp(self):
        self.downloads = {}
        original = st.download_button

        def capture(label, data, *args, **kwargs):
            self.downloads[kwargs.get("file_name")] = data
            return original(label, data, *args, **kwargs)

        shim = patch("streamlit.download_button", side_effect=capture)
        shim.start()
        self.addCleanup(shim.stop)
        self.app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40).run()

    def choose(self, widgets, label, value):
        next(w for w in widgets if w.label == label).set_value(value).run()
        self.assertFalse(self.app.exception)

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.error)

    def test_manual_ui_both_endpoints_both_routes(self):
        app = self.app
        app.sidebar.radio[0].set_value("Single chemical").run()
        for model in MODELS.values():
            self.choose(app.radio, "Input route", model["family"])
            self.choose(app.selectbox, "Scientific category", "Plant cuticle")
            self.choose(app.selectbox, "Property model", model["id"])
            if model["family"] == "Two-parameter LFER":
                self.choose(app.radio, "How should logKow and logKaw be supplied?", "Enter values manually")
            else:
                self.assertEqual({w.label for w in app.number_input},
                                 {key + " descriptor" for key in model["required_inputs"]})
            self.click("Calculate property")
            key = model["result_column"]
            table = pd.read_csv(io.BytesIO(self.downloads[key + ".csv"]))
            self.assertAlmostEqual(table.loc[0, key], EXPECTED[key], places=12)
            self.assertNotIn("species", table)
            self.assertTrue(any(f"{EXPECTED[key]:.4f}" in m.value for m in app.markdown))

    def test_example_all_four_and_download(self):
        app = self.app
        app.sidebar.radio[0].set_value("Batch screening").run()
        self.choose(app.radio, "Table source", "Naphthalene example")
        self.click("Run batch calculation")
        result = pd.read_csv(io.BytesIO(self.downloads["chempartition_atlas_results.csv"]))
        for key, value in EXPECTED.items():
            self.assertAlmostEqual(result.loc[0, key], value, places=12)
        self.assertEqual(result.loc[0, "cuticle_version"], load_registry()["release"])

    def test_batch_user_file_partial_inputs(self):
        app = self.app
        file = io.BytesIO(b"name,E,S,B,V,L\nNaphthalene,1.34,.92,.2,1.0854,5.161\nMissing,1,1,,1,1\n")
        file.name = "partial.csv"
        with patch("streamlit.file_uploader", side_effect=lambda *a, **k: (file.seek(0), file)[1]):
            app.sidebar.radio[0].set_value("Batch screening").run()
            self.choose(app.radio, "Model scope", "Plant cuticle")
            self.click("Run batch calculation")
        out = pd.read_csv(io.BytesIO(self.downloads["chempartition_atlas_results.csv"]))
        self.assertEqual(set(out).intersection(EXPECTED), {"log_Kcw_ASM"})
        self.assertTrue(pd.isna(out.loc[1, "log_Kcw_ASM"]))
        self.assertIn("B", out.loc[1, "log_Kcw_ASM_range_flag"])

    def test_henry_conversion_and_export(self):
        app = self.app
        app.sidebar.radio[0].set_value("Single chemical").run()
        self.choose(app.selectbox, "Scientific category", "Plant cuticle")
        self.choose(app.radio, "How should logKow and logKaw be supplied?", "Enter values manually")
        self.choose(app.radio, "Air-water input", "Convert a Henry constant")
        self.click("Calculate property")
        row = pd.read_csv(io.BytesIO(self.downloads["log_Kcw_PM.csv"])).iloc[0]
        self.assertAlmostEqual(row.log_kaw, henry_to_log_kaw(row.henry_volatility_constant,
                                                          row.henry_unit, row.temperature_k))

    def test_retrieved_input_provenance_without_network(self):
        app = self.app
        app.sidebar.radio[0].set_value("Single chemical").run()
        self.choose(app.selectbox, "Scientific category", "Plant cuticle")
        self.choose(app.radio, "How should logKow and logKaw be supplied?", "Retrieve from EPA CompTox")
        def selected(key, label):
            return SelectedProperty(key, key, SAMPLE.iloc[0][key], "example", "example", label, "Test record")

        app.session_state["comptox_bundle"] = ChemicalInputBundle(
            "91-20-3", {"preferredName": "Naphthalene", "casrn": "91-20-3"},
            selected("log_kow", "Experimental fixture"), selected("log_kaw", "Estimated fixture"),
            "mixed", "Mixed fixture", "Example timestamp",
        )
        app.run()
        self.click("Calculate property with the selected inputs")
        result = pd.read_csv(io.BytesIO(self.downloads["chempartition_atlas_result_with_provenance.csv"]))
        self.assertAlmostEqual(result.loc[0, "log_Kcw_PM"], EXPECTED["log_Kcw_PM"], places=12)
        self.assertEqual(result.loc[0, "log_kaw_basis"], "Estimated fixture")
        self.assertNotIn("species", result)

    def test_comptox_lookup_feeds_both_cuticle_models_and_batch(self):
        """Use representative EPA response shapes. Keep this test offline."""
        from partition_workbench.comptox import CompToxClient, HENRY_NAME, LOG_KOW_NAME

        def response(client, path):
            if path.startswith("/search/equal/"):
                return [{"preferredName": "Example", "dtxsid": "DTXSID0000001", "casrn": "91-20-3"}]
            if path.startswith("/property/summary/"):
                return [{"propName": LOG_KOW_NAME, "experimentalMedian": 3.3, "experimentalCount": 1}]
            if path.startswith("/property/experimental/"):
                return [{"propName": HENRY_NAME, "propUnit": "atm-m3/mole",
                         "propValue": 0.00045, "expDetailsTemperatureC": 25.0, "sourceName": "Fixture"}]
            if path.startswith("/property/predicted/"):
                return []
            self.fail(f"Unexpected lookup {path}")

        app = self.app
        app.secrets["CTX_API_KEY"] = "mock-lookup-only"
        supplied = io.BytesIO(b"name,casrn\nExample,91-20-3\n")
        supplied.name = "example.csv"
        with patch.object(CompToxClient, "_get_json", response), patch(
            "urllib.request.urlopen", side_effect=AssertionError("network disabled")
        ), patch("streamlit.file_uploader", side_effect=lambda *a, **k: (supplied.seek(0), supplied)[1]):
            app.sidebar.radio[0].set_value("Single chemical").run()
            self.choose(app.selectbox, "Scientific category", "Plant cuticle")
            self.choose(app.radio, "How should logKow and logKaw be supplied?", "Retrieve from EPA CompTox")
            next(w for w in app.text_input if w.label == "Chemical identifier").set_value("91-20-3")
            self.click("Retrieve and evaluate inputs")
            expected = {}
            for model_id in ("tp_cuticle_water", "tp_cuticle_air"):
                model = MODELS[model_id]
                key = model["result_column"]
                self.choose(app.selectbox, "Property model", model_id)
                self.click("Calculate property with the selected inputs")
                data = self.downloads["chempartition_atlas_result_with_provenance.csv"]
                row = pd.read_csv(io.BytesIO(data)).iloc[0]
                self.assertEqual(row.log_kow_basis, "Experimental")
                self.assertEqual(row.log_kaw_basis, "Experimental")
                inputs = {"log_kow": 3.3, "log_kaw": henry_to_log_kaw(0.00045, "atm m3 mol-1", 298.15)}
                expected[key] = evaluate_model(model, inputs)["estimate"]
                self.assertAlmostEqual(row[key], expected[key], places=12)
            app.sidebar.radio[0].set_value("Batch screening").run()
            self.click("Retrieve missing inputs from EPA CompTox")
            self.choose(app.radio, "Model scope", "Plant cuticle")
            self.click("Run batch calculation")
            result = pd.read_csv(io.BytesIO(self.downloads["chempartition_atlas_results.csv"])).iloc[0]
            for key, value in expected.items():
                self.assertAlmostEqual(result[key], value, places=12)

    def test_preview_evidence_download(self):
        self.app.sidebar.radio[0].set_value("Evidence & datasets").run()
        self.assertFalse(self.app.exception)
        self.assertEqual({m["id"] for m in json.loads(self.downloads["plant_cuticle_models.json"])},
                         set(MODELS))


if __name__ == "__main__":
    unittest.main()
