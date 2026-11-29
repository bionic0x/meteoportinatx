"""GEO-07 07-2a: cobertura y universo de días elegibles (solo disponibilidad, sin valores meteorológicos)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import geo07_coverage_core as c  # noqa: E402


class Coverage(unittest.TestCase):
    def test_day_fraction_bounds(self):
        self.assertEqual(c.day_fraction(24, 24), 1.0)
        self.assertEqual(c.day_fraction(50, 48), 1.0)       # duplicados no superan 1
        self.assertAlmostEqual(c.day_fraction(36, 48), 0.75)

    def test_monthly_completeness_counts_missing_days_as_zero(self):
        daily = {date(2021, 2, d): 1.0 for d in range(1, 15)}      # 14 de 28 días
        m = c.monthly_completeness(daily, date(2021, 2, 1), date(2021, 3, 31))
        self.assertAlmostEqual(m[(2021, 2)], 0.5)
        self.assertEqual(m[(2021, 3)], 0.0)

    def test_monthly_completeness_respects_period_edges(self):
        daily = {date(2021, 1, d): 1.0 for d in range(20, 32)}
        m = c.monthly_completeness(daily, date(2021, 1, 20), date(2021, 1, 31))
        self.assertEqual(m, {(2021, 1): 1.0})

    def test_criterion(self):
        self.assertEqual(c.criterion({(2020, m): 0.9 for m in range(1, 13)}), (True, 1.0))
        months = {(2020, m): (0.9 if m <= 8 else 0.5) for m in range(1, 13)}
        ok, frac = c.criterion(months)
        self.assertFalse(ok)
        self.assertAlmostEqual(frac, 8 / 12)
        self.assertEqual(c.criterion({}), (False, 0.0))

    def test_usable_days_need_all_variables(self):
        d1, d2 = date(2020, 1, 1), date(2020, 1, 2)
        st = {"T": {d1: 1.0, d2: 1.0}, "HR": {d1: 1.0, d2: 0.5}}
        self.assertEqual(c.usable_days(st, ["T", "HR"]), {d1})
        self.assertEqual(c.usable_days(st, ["T", "P"]), set())          # variable ausente: UNKNOWN, no cero

    def test_pair_universe(self):
        d1, d2, d3 = date(2020, 12, 31), date(2021, 1, 1), date(2021, 1, 2)
        a = {"T": {d1: 1.0, d2: 1.0, d3: 1.0}}
        b = {"T": {d1: 1.0, d3: 0.9}}
        self.assertEqual(c.pair_universe(a, b, ["T"], d1, d3), {2020: (1, 1), 2021: (1, 2)})


if __name__ == "__main__":
    unittest.main()
