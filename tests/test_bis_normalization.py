import unittest
from data_pipeline.normalize_bis import period_frequency

class BISPeriodFrequencyTests(unittest.TestCase):
    def test_monthly(self):
        self.assertEqual(period_frequency("2026-01"), "monthly")
    def test_daily(self):
        self.assertEqual(period_frequency("2026-11-05"), "daily")
    def test_quarterly(self):
        self.assertEqual(period_frequency("2026-Q1"), "quarterly")
    def test_invalid(self):
        for value in ("2026-13","2026-Q5","2026-02-30","Series","2026-1"):
            self.assertIsNone(period_frequency(value))

if __name__ == "__main__":
    unittest.main()
