"""AX-E4b: thermal bounds, missing evidence and hypothetical mass balance."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_acoplamiento as ac  # noqa: E402


class AxCoupling(unittest.TestCase):
    def setUp(self):
        self.p = ac.gs.SUPUESTOS["central"]
        self.cfg = {"capacity_m3": 100, "initial_storage_m3": 60, "refill_m3h": 5,
                    "max_outflow_m3h": 30, "edf_fraction_of_refill": .6,
                    "edf_head_m": 1030, "pump_efficiency": .7}

    def test_bounds_not_false_zero(self):
        d = ac.demand_bounds([-10, 5, None], self.p)
        self.assertAlmostEqual(d["known_m3"], 18)
        self.assertAlmostEqual(d["possible_upper_m3"], 36)
        self.assertEqual(d["unknown_assets"], 1)

    def test_storage_and_missing_input(self):
        ds = [ac.demand_bounds([-10, -10], self.p), ac.demand_bounds([None], self.p),
              ac.demand_bounds([-10], self.p)]
        self.assertEqual(ac.scenario_delivery(ds, None, self.p)["status"], "UNKNOWN")
        r = ac.scenario_delivery(ds, self.cfg, self.p)
        self.assertEqual(r["hourly"][0]["delivered_m3"], 30)
        self.assertEqual(r["hourly"][0]["end_m3"], 35)
        self.assertEqual(r["hourly"][1:], [None, None])

    def test_no_production_claim(self):
        d = {"kind": "SHADOW", "times": ["2026-12-17T00:00:00+00:00"],
             "assets": [{"id": "test", "tw_median_c": [-8]}]}
        r = ac.couple(d)["scenarios"]["central"]
        self.assertIsNone(r["actual_production_m3"])
        self.assertIsNone(r["actual_energy_kwh"])
        self.assertEqual(r["hydraulic_delivery"]["status"], "UNKNOWN")

    def test_time_axis_rejects_gaps(self):
        with self.assertRaises(ValueError):
            ac.validate_axis(["2026-12-17T00:00:00+00:00", "2026-12-17T02:00:00+00:00"])


if __name__ == "__main__":
    unittest.main()
