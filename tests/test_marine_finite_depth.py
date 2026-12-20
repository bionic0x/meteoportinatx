"""Synthetic tests of finite-depth linear physics, not coastal validation."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from marine_finite_depth import G, dispersion, propagate  # noqa: E402


class DispersionTests(unittest.TestCase):
    def test_exact_residual_and_limits(self):
        for t in (1, 4, 9, 20, 30):
            for d in (0.1, 2, 20, 100, 6000):
                r = dispersion(t, d)
                self.assertLess(r["relative_dispersion_residual"], 1e-12)
                self.assertGreater(r["group_speed_m_s"], 0)
                self.assertLessEqual(r["group_speed_m_s"], r["phase_speed_m_s"])
        deep = dispersion(9, 6000)
        self.assertAlmostEqual(deep["group_speed_m_s"], G*9/(4*math.pi), places=10)
        shallow = dispersion(30, 0.1)
        self.assertLess(abs(shallow["group_speed_m_s"]/math.sqrt(G*.1)-1), .001)

    def test_invalid_inputs(self):
        for t, d in ((0, 10), (8, 0), (float("nan"), 10), (8, None), (True, 20)):
            with self.assertRaises(ValueError):
                dispersion(t, d)


class PropagationTests(unittest.TestCase):
    def run_profile(self, hs, depths, angle=0):
        return propagate(hs, 9, depths, angle, period_kind="representative_narrowband",
                         parallel_contours_confirmed=True)

    def test_shoaling_and_flux(self):
        r = self.run_profile(.5, [600, 50, 30, 10])
        self.assertEqual(r["status"], "DIAGNOSTIC")
        for row in r["rows"]:
            self.assertAlmostEqual(row["flux_residual_kw_m"], 0, places=10)
            self.assertEqual(row["refraction_coefficient"], 1)
        for i, expected in enumerate((.975, .928, .956), 1):
            self.assertAlmostEqual(r["rows"][i]["shoaling_coefficient"], expected, delta=.01)

    def test_snell_and_symmetry(self):
        a = self.run_profile(.5, [600, 40, 20, 10], 45)
        b = self.run_profile(.5, [600, 40, 20, 10], -45)
        self.assertEqual(a["status"], "DIAGNOSTIC")
        self.assertLess(a["rows"][-1]["angle_deg"], 45)
        for x, y in zip(a["rows"], b["rows"]):
            self.assertAlmostEqual(x["angle_deg"], -y["angle_deg"])
            self.assertAlmostEqual(x["hs_m"], y["hs_m"])
            self.assertAlmostEqual(x["flux_residual_kw_m"], 0, places=10)
            self.assertAlmostEqual(math.sin(math.radians(x["angle_deg"]))/x["phase_speed_m_s"],
                                   math.sin(math.pi/4)/a["rows"][0]["phase_speed_m_s"])

    def test_breaking_gate_propagates_unknown(self):
        r = self.run_profile(2, [100, 30, 1, 20])
        self.assertEqual(r["status"], "PARTIAL")
        self.assertEqual(r["rows"][2]["reason"], "POTENTIAL_BREAKING_LINEAR_MODEL_INVALID")
        self.assertIsNone(r["rows"][2]["hs_m"])
        self.assertIsNone(r["rows"][3]["normal_flux_kw_m"])

    def test_refraction_turning_and_zero(self):
        r = self.run_profile(.1, [1, 100], 60)
        self.assertEqual(r["rows"][-1]["reason"], "TURNING_OR_GRAZING_LIMIT")
        z = self.run_profile(0, [100, 5])
        self.assertEqual(z["rows"][-1]["hs_m"], 0)
        self.assertEqual(z["rows"][-1]["normal_flux_kw_m"], 0)

    def test_no_implicit_geometry_or_period(self):
        self.assertEqual(propagate(1, 9, [100, 10], 0, period_kind="representative_narrowband")["status"], "UNKNOWN")
        self.assertEqual(propagate(1, 9, [100, 10], 0, period_kind="peak",
                                   parallel_contours_confirmed=True)["status"], "UNKNOWN")
        self.assertEqual(self.run_profile(1, [100, None])["status"], "UNKNOWN")
        self.assertFalse(self.run_profile(.1, [100, 10])["ledger_eligible"])


if __name__ == "__main__":
    unittest.main()
