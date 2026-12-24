import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_xema_native_m2 import bracket, LEVELS, STATIONS


class NativeStationBracket(unittest.TestCase):
    def row(self):
        return {"sp": 81000, "levels": {p: {"z": (1800+(800-p)*10)*9.80665,
                                            "t": 280-(800-p)*.07} for p in LEVELS if p < 810}}

    def test_strict_temperature_only(self):
        result = bracket(self.row(), 2050)
        self.assertEqual(result["state"], "EXPERIMENTAL")
        self.assertEqual(result["bracket_hpa"], [800, 750])
        self.assertAlmostEqual(result["temperature_c"], 5.1)
        self.assertNotIn("wet_bulb_c", result)

    def test_below_and_above_support(self):
        for target in (1098, 9999):
            self.assertEqual(bracket(self.row(), target)["reason"], "OUTSIDE_PRESSURE_SUPPORT")

    def test_missing_and_nonmonotonic(self):
        row = self.row()
        del row["levels"][750]
        self.assertEqual(bracket(row, 2050)["reason"], "MISSING_ABOVE_SURFACE_LEVEL")
        row = self.row()
        row["levels"][750]["z"] = 100
        self.assertEqual(bracket(row, 2050)["reason"], "INVALID_VERTICAL_ORDER")

    def test_gap_and_subsurface(self):
        row = self.row()
        for p in row["levels"]:
            if p < 800:
                row["levels"][p]["z"] += 2000*9.80665
        row["levels"][850] = {"z": 1098*9.80665, "t": 290}
        self.assertEqual(bracket(row, 2050)["reason"], "GAP_EXCEEDS_1500_M")
        self.assertEqual(bracket(row, 1098)["reason"], "OUTSIDE_PRESSURE_SUPPORT")

    def test_station_roster(self):
        self.assertEqual(set(STATIONS), {"DP", "Z3", "Z9", "ZD"})


if __name__ == "__main__":
    unittest.main()
