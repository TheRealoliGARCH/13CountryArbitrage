import csv, json, tempfile, unittest
from pathlib import Path
from data_pipeline.country_coverage_audit import audit
from data_pipeline.country_panel import COUNTRIES, MODULE_ROLES

class CountryCoverageAuditTests(unittest.TestCase):
    def test_complete_matrix_and_frequency_reconciliation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); out=root/"out"
            cells=[]
            for module,roles in MODULE_ROLES.items():
                for role in roles:
                    for code in COUNTRIES:
                        n=1 if code=="CH" else 0
                        cells.append({
                            "module":module,"country_code":code,"country_name":COUNTRIES[code],
                            "country_role":role,"series_rows":n,"numeric_observations":n,
                            "first_period":"2020-01" if n else "","last_period":"2020-01" if n else "",
                            "daily_observations":0,"monthly_observations":n,"quarterly_observations":0,
                            "coverage_status":"observed" if n else "no_numeric_observations"})
            cp=root/"13_country_coverage_matrix.csv"
            with cp.open("w",newline="",encoding="utf-8") as f:
                w=csv.DictWriter(f,fieldnames=list(cells[0]));w.writeheader();w.writerows(cells)
            np=root/"country_coverage.csv"
            with np.open("w",newline="",encoding="utf-8") as f:
                w=csv.DictWriter(f,fieldnames=["module","country_dimension","country_code"]);w.writeheader()
            mp=root/"normalization_manifest.json";mp.write_text(json.dumps({"modules":{m:{} for m in MODULE_ROLES}}))
            result=audit(cp,np,mp,out)
            self.assertEqual(result["observed_coverage_cells"],130)
            self.assertEqual(result["zero_numeric_observation_cells"],130-10)
            self.assertTrue((out/"13_country_coverage_audit.csv").exists())
            self.assertTrue((out/"13_country_module_role_summary.csv").exists())

    def test_rejects_incomplete_matrix(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            cp=root/"coverage.csv";cp.write_text("module,country_code,country_name,country_role,series_rows,numeric_observations,first_period,last_period,daily_observations,monthly_observations,quarterly_observations,coverage_status\n")
            np=root/"normalized.csv";np.write_text("module,country_dimension,country_code\n")
            mp=root/"manifest.json";mp.write_text('{"modules":{}}')
            with self.assertRaises(ValueError):
                audit(cp,np,mp,root/"out")

if __name__=="__main__": unittest.main()
