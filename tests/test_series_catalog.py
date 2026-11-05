import csv
import gzip
import tempfile
import unittest
from pathlib import Path

from data_pipeline.country_panel import COUNTRIES, MODULE_ROLES
from data_pipeline.series_catalog import collect_series, build_comparability_and_overlap


class SeriesCatalogueTests(unittest.TestCase):
    def _write_panels(self, root):
        for module, roles in MODULE_ROLES.items():
            for role in roles:
                for code in COUNTRIES:
                    path = root / "country_panels" / module.lower() / role.lower() / f"{code.lower()}_long.csv.gz"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    fields = [role, "INSTRUMENT", "UNIT", "COUNTRY_ROLE", "COUNTRY_CODE",
                              "OBS_PERIOD", "OBS_FREQUENCY", "OBS_VALUE"]
                    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
                        writer = csv.DictWriter(handle, fieldnames=fields)
                        writer.writeheader()
                        if module == "CBPOL" and role == "REF_AREA":
                            # Identical non-target dimensions across countries; a deliberate period gap.
                            writer.writerow({role: code, "INSTRUMENT": "POLICY_RATE", "UNIT": "PERCENT",
                                "COUNTRY_ROLE": role, "COUNTRY_CODE": code, "OBS_PERIOD": "2020-01",
                                "OBS_FREQUENCY": "monthly", "OBS_VALUE": "1.0"})
                            writer.writerow({role: code, "INSTRUMENT": "POLICY_RATE", "UNIT": "PERCENT",
                                "COUNTRY_ROLE": role, "COUNTRY_CODE": code, "OBS_PERIOD": "2020-03",
                                "OBS_FREQUENCY": "monthly", "OBS_VALUE": "1.2"})
                            if code == "AU":
                                writer.writerow({role: code, "INSTRUMENT": "POLICY_RATE_DAILY", "UNIT": "PERCENT",
                                    "COUNTRY_ROLE": role, "COUNTRY_CODE": code, "OBS_PERIOD": "2020-03-31",
                                    "OBS_FREQUENCY": "daily", "OBS_VALUE": "1.3"})

    def test_catalogue_identity_and_exact_cross_country_match(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._write_panels(root)
            catalogue, file_count = collect_series(root)
            self.assertEqual(file_count, sum(len(roles) * len(COUNTRIES) for roles in MODULE_ROLES.values()))
            cbpol = [r for r in catalogue if r["module"] == "CBPOL"]
            self.assertEqual(len(cbpol), 18)  # 17 monthly series plus AU's separate daily series.
            au = [r for r in cbpol if r["country_code"] == "AU"]
            self.assertEqual({r["frequency_profile"] for r in au}, {"monthly", "daily"})
            self.assertTrue(all(r["missing_period_statistics"] == "not_computed_expected_calendar_not_defined" for r in cbpol))
            groups, overlaps = build_comparability_and_overlap(catalogue)
            shared = [r for r in groups if r["module"] == "CBPOL" and r["country_count"] == 17]
            self.assertEqual(len(shared), 1)
            self.assertEqual(shared[0]["frequency_consistent_across_countries"], "yes")
            shared_overlap = [r for r in overlaps if r["module"] == "CBPOL" and r["country_count"] == 17]
            self.assertEqual(len(shared_overlap), 1)
            self.assertEqual(shared_overlap[0]["common_period_count"], 2)
            self.assertEqual(shared_overlap[0]["common_first_period"], "2020-01")
            self.assertEqual(shared_overlap[0]["common_last_period"], "2020-03")

    def test_missing_panel_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):
                collect_series(Path(td))


if __name__ == "__main__":
    unittest.main()
