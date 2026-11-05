import csv
import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.country_coverage_audit import audit
from data_pipeline.country_panel import COUNTRIES, MODULE_ROLES


class CountryCoverageAuditTests(unittest.TestCase):
    def _fixtures(self, root, mismatch=False):
        cells = []
        normalized = []
        for module, roles in MODULE_ROLES.items():
            for role in roles:
                for code in COUNTRIES:
                    count = 1 if code == "CH" else 0
                    first = last = "2020-01" if count else ""
                    cells.append({
                        "module": module, "country_code": code, "country_name": COUNTRIES[code],
                        "country_role": role, "series_rows": count,
                        "numeric_observations": count, "first_period": first, "last_period": last,
                        "daily_observations": 0, "monthly_observations": count,
                        "quarterly_observations": 0,
                        "coverage_status": "observed" if count else "no_numeric_observations",
                    })
                    if count or code != "CH":
                        normalized.append({
                            "module": module, "country_dimension": role, "country_code": code,
                            "series_rows": count + (1 if mismatch and code == "CH" else 0),
                            "numeric_observation_cells": count,
                            "first_period": first, "last_period": last,
                            "daily_observations": 0, "monthly_observations": count,
                            "quarterly_observations": 0,
                        })
        coverage_path = root / "13_country_coverage_matrix.csv"
        with coverage_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(cells[0]))
            writer.writeheader()
            writer.writerows(cells)
        normalized_path = root / "country_coverage.csv"
        with normalized_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(normalized[0]))
            writer.writeheader()
            writer.writerows(normalized)
        manifest_path = root / "normalization_manifest.json"
        manifest_path.write_text(json.dumps({"modules": {m: {} for m in MODULE_ROLES}}))
        return coverage_path, normalized_path, manifest_path

    def test_complete_matrix_reconciles_upstream_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            coverage, normalized, manifest = self._fixtures(root)
            result = audit(coverage, normalized, manifest, root / "out")
            self.assertEqual(result["observed_coverage_cells"], 170)
            self.assertEqual(result["upstream_reconciled_cells"], 170)
            self.assertEqual(result["zero_numeric_observation_cells"], 160)
            self.assertTrue((root / "out" / "13_country_coverage_audit.csv").exists())
            self.assertTrue((root / "out" / "13_country_module_role_summary.csv").exists())
            self.assertTrue((root / "out" / "13_country_coverage_audit.json").exists())

    def test_rejects_upstream_count_mismatch(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            coverage, normalized, manifest = self._fixtures(root, mismatch=True)
            with self.assertRaisesRegex(ValueError, "Upstream reconciliation failed"):
                audit(coverage, normalized, manifest, root / "out")

    def test_rejects_incomplete_panel_matrix(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            coverage = root / "coverage.csv"
            coverage.write_text(
                "module,country_code,country_name,country_role,series_rows,numeric_observations,"
                "first_period,last_period,daily_observations,monthly_observations,"
                "quarterly_observations,coverage_status\n",
                encoding="utf-8",
            )
            normalized = root / "normalized.csv"
            normalized.write_text(
                "module,country_dimension,country_code,series_rows,numeric_observation_cells,"
                "first_period,last_period,daily_observations,monthly_observations,quarterly_observations\n",
                encoding="utf-8",
            )
            manifest = root / "manifest.json"
            manifest.write_text('{"modules":{}}', encoding="utf-8")
            with self.assertRaises(ValueError):
                audit(coverage, normalized, manifest, root / "out")


if __name__ == "__main__":
    unittest.main()
