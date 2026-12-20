"""Unittest-compatible reproducibility-evidence checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class EvidenceTests(unittest.TestCase):
    def test_manifested_dataset_files_match_rows_and_hashes(self):
        manifest = json.loads((ROOT / "evidence" / "dataset_manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(manifest["original_files_modified"])
        self.assertEqual(len(manifest["datasets"]), manifest["summary"]["normalized_dataset_files"])
        for entry in manifest["datasets"]:
            self.assertTrue(entry.get("download_enabled") is True, entry["dataset_id"])
            self.assertTrue(entry.get("source_license"), entry["dataset_id"])
            self.assertTrue(entry.get("source_url"), entry["dataset_id"])
            path = ROOT / entry["file"]
            self.assertTrue(path.is_file(), entry["dataset_id"])
            self.assertEqual(len(pd.read_csv(path)), entry["rows"], entry["dataset_id"])
            self.assertEqual(file_sha256(path), entry["sha256"], entry["dataset_id"])

    def test_every_published_model_has_row_level_evidence(self):
        registry = json.loads((ROOT / "model_registry.json").read_text(encoding="utf-8"))
        audit = pd.read_csv(ROOT / "evidence" / "reproducibility_audit.csv")
        published = [model for model in registry["models"] if model.get("status") != "research_preview"]
        self.assertEqual(len(audit), len(published))
        self.assertEqual(len(audit), 28)
        self.assertTrue(audit["model_id"].is_unique)
        self.assertEqual(set(audit["model_id"]), {model["id"] for model in published})
        self.assertTrue((pd.to_numeric(audit["available_row_count"], errors="coerce") > 0).all())
        self.assertFalse((audit["audit_class"] == "requires_source_review").any())

    def test_source_equations_reproduce(self):
        audit = pd.read_csv(ROOT / "evidence" / "reproducibility_audit.csv").set_index("model_id")
        for model_id in ["tp_structural_protein", "tp_bsa", "ab_pe_esabv", "ab_pe_sabvl"]:
            self.assertEqual(audit.loc[model_id, "audit_class"], "exact_row_level_reproduction")
            self.assertLessEqual(float(audit.loc[model_id, "max_abs_coefficient_delta"]), 0.005)
            self.assertLessEqual(
                abs(float(audit.loc[model_id, "fit_r2"]) - float(audit.loc[model_id, "published_r2"])),
                0.001,
            )

    def test_restricted_source_rows_are_linked_not_redistributed(self):
        manifest = json.loads((ROOT / "evidence" / "dataset_manifest.json").read_text(encoding="utf-8"))
        entries = manifest["source_only_datasets"]
        self.assertEqual(len(entries), 13)
        self.assertEqual(sum(entry["dataset_id"].startswith("sensory_") for entry in entries), 9)
        self.assertTrue(all(entry.get("source_license") for entry in entries))
        self.assertTrue(all(entry["row_level_verified"] for entry in entries))
        self.assertTrue(all(entry["download_enabled"] is False for entry in entries))
        self.assertTrue(all("file" not in entry for entry in entries))


if __name__ == "__main__":
    unittest.main()
