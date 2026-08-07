from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from partition_workbench.imports import canonicalise_columns
from partition_workbench.inputs import R_ATM_M3_PER_MOL_K, henry_to_log_kaw
from partition_workbench.models import evaluate_model, evaluate_table, load_registry
from partition_workbench.tissue_distribution import (
    PHASES,
    composition_table,
    load_protein_reference,
    phase_log_partition_values,
    phase_log_partitions,
    relative_tissue_distribution,
    tissue_distribution_for_compound,
)


class ScientificModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()
        cls.models = {model["id"]: model for model in cls.registry["models"]}

    def test_registry_has_unique_models_and_valid_references(self):
        ids = [model["id"] for model in self.registry["models"]]
        references = {reference["id"] for reference in self.registry["references"]}
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 28)
        for model in self.registry["models"]:
            self.assertIn(model["source_id"], references)
            self.assertTrue(model["required_inputs"])
            self.assertGreater(model["n"], 0)
            self.assertGreaterEqual(model["r2"], 0)
            self.assertGreater(model["rmse"], 0)

    def test_skin_equation(self):
        result = evaluate_model(
            self.models["tp_skin"], {"log_kow": 3.0, "log_kaw": -2.0}
        )
        self.assertAlmostEqual(result["estimate"], -4.31, places=10)

    def test_lipid_equations(self):
        values = {"log_kow": 3.0, "log_kaw": -2.0}
        storage = evaluate_model(self.models["tp_storage_lipid"], values)
        phospholipid = evaluate_model(self.models["tp_phospholipid"], values)
        self.assertAlmostEqual(storage["estimate"], 2.932, places=10)
        self.assertAlmostEqual(phospholipid["estimate"], 3.075, places=10)

    def test_protein_equations(self):
        values = {"log_kow": 3.0, "log_kaw": -2.0}
        structural = evaluate_model(self.models["tp_structural_protein"], values)
        bsa = evaluate_model(self.models["tp_bsa"], values)
        self.assertAlmostEqual(structural["estimate"], 1.657, places=10)
        self.assertAlmostEqual(bsa["estimate"], 2.47, places=10)

    def test_air_blood_species_offset(self):
        model = self.models["tp_air_blood"]
        values = {"log_kow": 3.0, "log_kaw": -2.0}
        human = evaluate_model(model, values, species="human")
        rat = evaluate_model(model, values, species="rat")
        self.assertAlmostEqual(human["estimate"], 2.728, places=10)
        self.assertAlmostEqual(rat["estimate"] - human["estimate"], 0.161, places=10)

    def test_pe_esabv_equation(self):
        values = {"E": 0.5, "S": 0.6, "A": 0.1, "B": 0.3, "V": 1.0}
        result = evaluate_model(self.models["ab_pe_esabv"], values)
        self.assertAlmostEqual(result["estimate"], 1.7293, places=10)

    def test_henry_conversion_is_dimensionless(self):
        temperature = 298.15
        h_value = R_ATM_M3_PER_MOL_K * temperature
        self.assertAlmostEqual(
            henry_to_log_kaw(h_value, "atm m3 mol-1", temperature),
            0.0,
            places=12,
        )

    def test_batch_keeps_invalid_rows_visible(self):
        data = pd.DataFrame(
            {"name": ["valid", "missing"], "log_kow": [3.0, None], "log_kaw": [-2.0, -2.0]}
        )
        output = evaluate_table(data, [self.models["tp_skin"]])
        self.assertAlmostEqual(output.loc[0, "log_Kp_skin"], -4.31)
        self.assertTrue(math.isnan(output.loc[1, "log_Kp_skin"]))

    def test_ufz_style_headers_are_normalized_without_b0_substitution(self):
        data = pd.DataFrame(
            {"Chemical name": ["x"], "CAS-RN": ["1-23-4"], "E": [0.5],
             "S": [0.6], "A": [0.1], "B0": [0.3], "V": [1.0], "L": [3.0]}
        )
        normalized, warnings = canonicalise_columns(data)
        self.assertIn("casrn", normalized.columns)
        self.assertIn("B0", normalized.columns)
        self.assertNotIn("B", normalized.columns)
        self.assertTrue(any("not B" in warning for warning in warnings))


    def test_dsstox_identifiers_are_kept_distinct(self):
        data = pd.DataFrame({
            "CAS-RN": ["1-23-4"],
            "DTXSID": ["DTXSID0000001"],
            "DTXCID": ["DTXCID0000001"],
        })
        normalized, _ = canonicalise_columns(data)
        self.assertEqual(normalized.loc[0, "casrn"], "1-23-4")
        self.assertEqual(normalized.loc[0, "dtxsid"], "DTXSID0000001")
        self.assertEqual(normalized.loc[0, "dtxcid"], "DTXCID0000001")

    def test_protein_reference_has_47_unique_chemicals(self):
        reference = load_protein_reference()
        self.assertEqual(len(reference), 47)
        self.assertEqual(reference["pfas"].nunique(), 47)

    def test_two_parameter_phase_equations_match_table_s8_rounding(self):
        reference = load_protein_reference()
        phase_values = phase_log_partitions(reference)
        self.assertLess(
            (phase_values["Structural protein"] - reference["log_k_structural_2p"])
            .abs().max(),
            0.0051,
        )
        self.assertLess(
            (phase_values["Albumin"] - reference["log_k_albumin_2p"])
            .abs().max(),
            0.0051,
        )

    def test_tissue_distribution_is_complete_and_normalized(self):
        distribution = relative_tissue_distribution()
        self.assertEqual(len(distribution), 47 * 3 * 5)
        totals = distribution.groupby(["tissue", "pfas"])["relative_percent"].sum()
        self.assertTrue((totals.sub(100.0).abs() < 1e-9).all())
        self.assertTrue(distribution["relative_percent"].between(0.0, 100.0).all())

    def test_figure4_reference_first_chemical(self):
        distribution = relative_tissue_distribution()
        first = distribution[distribution["pfas"] == "3:1FTOH"]
        expected = {
            "Liver": [4.279, 18.174, 63.978, 1.013, 12.555],
            "Muscle": [17.291, 14.565, 21.980, 2.354, 43.810],
            "Plasma": [23.308, 5.803, 4.494, 61.867, 4.527],
        }
        for tissue, expected_values in expected.items():
            values = (
                first[first["tissue"] == tissue]
                .sort_values("phase_order")["relative_percent"]
                .tolist()
            )
            for value, expected_value in zip(values, expected_values):
                self.assertAlmostEqual(value, expected_value, places=2)

    def test_generic_phase_coefficients_use_two_parameter_equations(self):
        values = phase_log_partition_values(3.0, -2.0)
        expected = {
            "Water": 0.0,
            "Storage lipid": 2.932,
            "Phospholipid": 3.075,
            "Albumin": 2.470,
            "Structural protein": 1.657,
        }
        for phase, expected_value in expected.items():
            self.assertAlmostEqual(values[phase], expected_value, places=12)

    def test_generic_tissue_distribution_accepts_any_neutral_chemical(self):
        distribution = tissue_distribution_for_compound("Benzene", 2.13, -2.75)
        self.assertEqual(len(distribution), 3 * 5)
        self.assertEqual(set(distribution["pfas"]), {"Benzene"})
        totals = distribution.groupby("tissue")["relative_percent"].sum()
        self.assertTrue((totals.sub(100.0).abs() < 1e-9).all())
        self.assertTrue(distribution["log_k_tissue_water"].map(math.isfinite).all())

    def test_generic_distribution_is_stable_for_extreme_finite_inputs(self):
        distribution = tissue_distribution_for_compound("Extreme", 1000.0, -500.0)
        totals = distribution.groupby("tissue")["relative_percent"].sum()
        self.assertTrue((totals.sub(100.0).abs() < 1e-9).all())
        self.assertTrue(distribution["relative_percent"].map(math.isfinite).all())
    def test_composition_table_is_normalized(self):
        table = composition_table()
        self.assertEqual(set(PHASES), set(table.columns) - {"Tissue"})
        totals = table[list(PHASES)].sum(axis=1)
        self.assertTrue((totals.sub(1.0).abs() < 2e-8).all())

if __name__ == "__main__":
    unittest.main()


