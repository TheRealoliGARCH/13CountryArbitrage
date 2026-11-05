import unittest
from data_pipeline.acquire_bis import is_period_column

class BISPeriodHeaderTests(unittest.TestCase):
    def test_monthly_headers(self):
        for value in ("1970-01", "2026-11"):
            with self.subTest(value=value):
                self.assertTrue(is_period_column(value))

    def test_daily_headers(self):
        for value in ("1970-01-01", "2026-11-05", "2000-02-29"):
            with self.subTest(value=value):
                self.assertTrue(is_period_column(value))

    def test_quarterly_headers(self):
        for value in ("1977-Q4", "2026-Q2"):
            with self.subTest(value=value):
                self.assertTrue(is_period_column(value))

    def test_invalid_headers(self):
        for value in ("REF_AREA", "Reference area", "2026-13", "2026-02-30",
                      "2026-Q5", "26-01", "", "2026-1"):
            with self.subTest(value=value):
                self.assertFalse(is_period_column(value))

if __name__ == "__main__":
    unittest.main()
