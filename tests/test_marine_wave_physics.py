"""Synthetic marine diagnostics; never substitute for real provider data."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from marine_wave_physics import compare_same_support, diagnose  # noqa: E402


class MarinePhysicsTests(unittest.TestCase):
    def test_energy_and_power(self):
        r = diagnose(2, 8, "energy", 100)
        self.assertAlmostEqual(r["energy_kj_m2"], 2.5138125)
        self.assertAlmostEqual(r["deep_water_power_kw_m"], 15.6994, places=3)
        self.assertFalse(r["operational"])
        self.assertFalse(r["ledger_eligible"])
        self.assertAlmostEqual(diagnose(4, 8, "energy", 100)["deep_water_power_kw_m"],
                               4 * r["deep_water_power_kw_m"])

    def test_no_period_substitution_or_shallow_projection(self):
        for kind in ("peak", "mean", "zero_crossing", None):
            self.assertIsNone(diagnose(2, 8, kind, 100)["deep_water_power_kw_m"])
        self.assertEqual(diagnose(2, 8, "energy", 5)["reason"],
                         "FINITE_DEPTH_SPECTRAL_TRANSFORMATION_REQUIRED")
        self.assertIsNone(diagnose(2, 8, "energy", None)["deep_water_power_kw_m"])

    def test_direction(self):
        r = diagnose(2, 8, "energy", 100, 0, "from", 180)
        self.assertEqual(r["propagation_to_deg"], 180)
        self.assertEqual(r["incoming_projection_kw_m"], r["deep_water_power_kw_m"])
        self.assertEqual(diagnose(2, 8, "energy", 100, 0, "to", 180)["incoming_projection_kw_m"], 0)
        self.assertEqual(diagnose(2, 8, "energy", 100, 90, "to", 180)["incoming_projection_kw_m"], 0)
        self.assertIsNone(diagnose(2, 8, "energy", 100, 0, None, 180)["incoming_projection_kw_m"])

    def test_missing_and_zero(self):
        self.assertEqual(diagnose(0, 8, "energy", 100)["deep_water_power_kw_m"], 0)
        for value in (None, float("nan"), -1, True):
            self.assertIsNone(diagnose(value, 8, "energy", 100)["energy_kj_m2"])

    def test_comparison(self):
        def row(i, a, b, same=True):
            t = f"2026-12-20T{i:02}:00:00Z"
            return dict(support_id="common-grid-1", valid_at_utc=t,
                        reference_support_id="common-grid-1" if same else "other-grid",
                        reference_valid_at_utc=t, a_hs_m=a, b_hs_m=b)
        data = [row(0, 0, 0), row(1, 3, 1), row(2, None, 0), row(3, 5, 0, False)]
        r = compare_same_support(data)
        self.assertEqual(r["paired"], 2)
        self.assertEqual(r["total"], 4)
        self.assertEqual(r["mean_a_minus_b"], 1)
        self.assertEqual(r["mean_absolute_difference"], 1)
        self.assertAlmostEqual(r["rms_difference"], math.sqrt(2))
        self.assertEqual(r["excluded"], {"SUPPORT_MISMATCH": 1, "MISSING_OR_INVALID": 1})
        self.assertIsNone(compare_same_support(data[2:])["mean_absolute_difference"])
        with self.assertRaises(ValueError):
            compare_same_support([data[0], data[0]])


if __name__ == "__main__":
    unittest.main()
