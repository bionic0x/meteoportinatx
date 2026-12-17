"""Ax hydraulic primitives: conservation, energy floor and UNKNOWN."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_hidraulica as ah  # noqa: E402


class AxHydraulics(unittest.TestCase):
    def test_static_energy_and_efficiency(self):
        floor = ah.lift_kwh(1, 1030, 1)
        self.assertAlmostEqual(floor, 2.80579, places=4)
        self.assertAlmostEqual(ah.lift_kwh(1, 1030, .7), floor / .7)
        with self.assertRaises(ValueError):
            ah.lift_kwh(1, 1030, 1.1)

    def test_mass_conservation_and_spill(self):
        r = ah.reservoir_step(90, 100, 30, 60, 40)
        self.assertEqual(r["spill_m3"], 20)
        self.assertEqual(r["delivered_m3"], 40)
        self.assertEqual(r["unmet_m3"], 20)
        self.assertEqual(r["end_m3"], 60)
        self.assertEqual(r["start_m3"] + r["inflow_m3"],
                         r["end_m3"] + r["spill_m3"] + r["delivered_m3"])

    def test_empty_and_unknown_are_different(self):
        self.assertEqual(ah.reservoir_step(0, 100, 0, 10, 20)["delivered_m3"], 0)
        self.assertIsNone(ah.reservoir_step(None, 100, 0, 10, 20))
        self.assertEqual(ah.reservoir_step(100, 100, 0, 10, 0)["delivered_m3"], 0)
        with self.assertRaises(ValueError):
            ah.reservoir_step(101, 100, 0, 10, 20)

    def test_historical_values_never_fill_current_inputs(self):
        reference = json.loads(ah.REFERENCE.read_text(encoding="utf-8"))
        d = ah.historical_diagnostic(reference)
        self.assertAlmostEqual(d["historic_mean_system_kwh_per_m3_water"], 7.2)
        self.assertTrue(all(v is None for v in d["current"].values()))
        self.assertEqual(d["kind"], "HISTORICAL_DIAGNOSTIC_NOT_FORECAST")


if __name__ == "__main__":
    unittest.main()
