import csv, tempfile, unittest, zipfile, gzip
from pathlib import Path
from data_pipeline.country_panel import COUNTRIES, MODULE_ROLES, build_panel

class CountryPanelTests(unittest.TestCase):
    def test_country_universe_and_roles(self):
        self.assertEqual(len(COUNTRIES),17)
        self.assertEqual({"IN", "FR", "PK", "RU"}.issubset(COUNTRIES), True)
        self.assertEqual(MODULE_ROLES["LBS_D_PUB"],["L_REP_CTY","L_CP_COUNTRY","L_PARENT_CTY"])
        self.assertEqual(MODULE_ROLES["CBS_PUB"],["L_REP_CTY","L_CP_COUNTRY"])

    def test_role_preserving_panel(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); archive=root/"WS_LBS_D_PUB_csv_col.zip"; out=root/"out"
            content=("L_REP_CTY,L_CP_COUNTRY,L_PARENT_CTY,FREQ,2026-01,2026-Q1\n"
                     "CH,US,CH,M,1.5,2.5\n"
                     "US,CH,US,M,3.5,\n"
                     "XX,XX,XX,M,9,9\n")
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("sample.csv",content)
            totals,coverage=build_panel(archive,"LBS_D_PUB",out)
            self.assertEqual(totals["output_observations"],9)
            by={(r["country_role"],r["country_code"]):r for r in coverage}
            self.assertEqual(by[("L_REP_CTY","CH")]["numeric_observations"],2)
            self.assertEqual(by[("L_CP_COUNTRY","US")]["numeric_observations"],2)
            self.assertEqual(by[("L_PARENT_CTY","CH")]["numeric_observations"],2)
            path=out/"country_panels"/"lbs_d_pub"/"l_rep_cty"/"ch_long.csv.gz"
            with gzip.open(path,"rt",encoding="utf-8") as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["COUNTRY_ROLE"],"L_REP_CTY")
            self.assertEqual(rows[0]["COUNTRY_CODE"],"CH")

if __name__=="__main__":
    unittest.main()
