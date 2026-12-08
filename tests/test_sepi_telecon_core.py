"""SEPI teleconexiones: lectura de CPC, alineación de inviernos y estadística, con datos sintéticos (sin red)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "sepi"))
import telecon_core as tc  # noqa: E402

TELE = """ STANDARDIZED NORTHERN HEMISPHERE TELECONNECTION INDICES

yyyy mm   NAO   EA    WP   EP/NP  PNA  EA/WR  SCA   TNH   POL  PT    Expl. Var.

1995 12  -1.64  0.57 -0.10 -2.18 -0.57  0.69 -0.89-99.90 -0.16  0.30   85.3
1996  1  -0.65 -0.53  0.10  0.20  0.30 -0.47  2.86-99.90 -0.42-99.90   75.1
1996  2   0.10  0.20  0.10  0.20  0.30  0.10-99.90  0.10 -0.42-99.90   75.1
1996  3  -1.30  1.00  0.10  0.20  0.30  0.40  0.10  0.10 -0.42-99.90   75.1
"""


class Parsing(unittest.TestCase):
    def test_glued_fields_and_missing_values(self):
        t = tc.parse_tele(TELE)
        self.assertEqual(t[(1995, 12)], {"NAO": -1.64, "EA": 0.57, "EAWR": 0.69, "SCA": -0.89})
        self.assertIsNone(t[(1996, 2)]["SCA"])          # -99.90 es ausente, nunca un valor
        self.assertEqual(t[(1996, 1)]["SCA"], 2.86)
        self.assertEqual(len(t), 4)                      # la cabecera no se lee como datos

    def test_oni_and_daily_nao(self):
        oni = tc.parse_oni(" SEAS  YR   TOTAL   ANOM\n  DJF 1998  28.81   2.22\n  JFM 1998  28.55   1.93\n")
        self.assertEqual(oni[("DJF", 1998)], 2.22)
        nao = tc.parse_daily_nao("year,month,day,nao\n1996,1,1,-1.2\n1996,1,2,nan\n1996,1,3,x\n")
        self.assertEqual(nao, {(1996, 1, 1): -1.2})      # nan y texto quedan fuera


class Winters(unittest.TestCase):
    def test_winter_starts_in_december(self):
        self.assertEqual(tc.winter_of(1995, 12), 1995)
        self.assertEqual(tc.winter_of(1996, 3), 1995)
        self.assertIsNone(tc.winter_of(1996, 4))
        self.assertIsNone(tc.winter_of(1995, 11))

    def test_complete_winter_and_oni_alignment(self):
        tele = tc.parse_tele(TELE)
        oni = {("DJF", 1996): -0.88, ("DJF", 1995): 0.99}
        days = {}
        for m, nd in ((12, 31), (1, 31), (2, 29), (3, 31)):   # 1996 es bisiesto
            y = 1995 if m == 12 else 1996
            for d in range(1, nd + 1):
                days[(y, m, d)] = -1.5 if d <= 2 else 0.0
        w = tc.winter_indices(tele, oni, days)[1995]
        self.assertAlmostEqual(w["NAO"], (-1.64 - 0.65 + 0.10 - 1.30) / 4)
        self.assertIsNone(w["SCA"])                      # un mes ausente invalida la media
        self.assertEqual(w["ONI_DJF"], -0.88)            # DJF del año de enero, no del de diciembre
        self.assertEqual(w["NAO_dias_neg"], 8.0)         # 2 días en cada uno de los 4 meses

    def test_non_leap_february_and_missing_oni(self):
        days = {}
        for m, nd in ((12, 31), (1, 31), (2, 28), (3, 31)):   # 1997 no es bisiesto
            y = 1996 if m == 12 else 1997
            for d in range(1, nd + 1):
                days[(y, m, d)] = -2.0 if d == 1 else 0.5
        w = tc.winter_indices({}, {}, days)[1996]
        self.assertEqual(w["NAO_dias_neg"], 4.0)
        self.assertIsNone(w["ONI_DJF"])                  # sin fila DJF no hay valor, ni cero

    def test_equal_monthly_sums_tie_in_ranks(self):
        rows = {}
        for y, vals in ((2000, (0.1, 0.2, 0.3, 0.4)), (2001, (0.4, 0.3, 0.2, 0.1))):
            for m, v in zip((12, 1, 2, 3), vals):
                rows[(y if m == 12 else y + 1, m)] = {"NAO": v, "EA": v, "EAWR": v, "SCA": v}
        w = tc.winter_indices(rows, {}, {})
        self.assertEqual(w[2000]["NAO"], w[2001]["NAO"])  # sin redondeo, 0.25 frente a 0.25000000000000006
        self.assertEqual(tc.ranks([w[2000]["NAO"], w[2001]["NAO"]]), [1.5, 1.5])

    def test_incomplete_daily_series_is_unknown_not_zero(self):
        tele = tc.parse_tele(TELE)
        days = {(1995, 12, d): -2.0 for d in range(1, 32)}
        self.assertIsNone(tc.winter_indices(tele, {}, days)[1995]["NAO_dias_neg"])


class Statistics(unittest.TestCase):
    def test_ranks_with_ties(self):
        self.assertEqual(tc.ranks([3, 1, 3, 2]), [3.5, 1.0, 3.5, 2.0])

    def test_spearman_monotonic_and_constant(self):
        self.assertAlmostEqual(tc.spearman([1, 2, 3, 4], [10, 20, 30, 1000]), 1.0)
        self.assertAlmostEqual(tc.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(tc.spearman([1, 2, 3], [5, 5, 5]))

    def test_bh_known_example(self):
        q = tc.bh_qvalues([0.01, 0.04, 0.03, 0.20])
        self.assertEqual([round(x, 4) for x in q], [0.04, 0.0533, 0.0533, 0.2])

    def test_permutation_and_bootstrap_are_reproducible(self):
        a = list(range(20))
        b = [x + (3 if x % 2 else -3) for x in a]
        p1 = tc.permutation_p(a, b, reps=500)
        self.assertEqual(p1, tc.permutation_p(a, b, reps=500))
        self.assertLess(p1, 0.01)
        self.assertGreaterEqual(p1, 1 / 501)            # nunca p = 0
        lo, hi = tc.block_bootstrap_ci(a, b, reps=300)
        self.assertEqual((lo, hi), tc.block_bootstrap_ci(a, b, reps=300))
        self.assertLessEqual(lo, tc.spearman(a, b))
        self.assertLessEqual(hi, 1.0)

    def test_null_association_is_not_significant(self):
        a = list(range(30))
        b = [(x * 7919) % 31 for x in a]                # orden pseudoaleatorio fijo
        self.assertGreater(tc.permutation_p(a, b, reps=500), 0.05)

    def test_percentile_rank(self):
        s = {1: 10.0, 2: 20.0, 3: 30.0, 4: 40.0}
        self.assertEqual(tc.percentile_rank(s, 4), 87.5)
        self.assertEqual(tc.percentile_rank(s, 1), 12.5)
        self.assertIsNone(tc.percentile_rank(s, 9))


if __name__ == "__main__":
    unittest.main()
