import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geo05_grandvalira_smooth import diagnose, build  # noqa: E402


def points(z):
    return [{"distance_m": i*30, "z_m": h} for i,h in enumerate(z)]


class SmoothingTests(unittest.TestCase):
    def test_endpoints_and_orientation(self):
        for z in ([2000, 1980, 1985, 1940], [1940, 1985, 1980, 2000]):
            r = diagnose(points(z))
            for s in r["scenarios"].values():
                self.assertEqual(s["endpoint_drop_m"], 60)
            self.assertEqual(r["scenarios"]["raw"]["cumulative_uphill_m"], 5)

    def test_missing_and_invalid(self):
        self.assertEqual(diagnose(points([2000, None, 1940]))["status"], "UNKNOWN")
        with self.assertRaises(ValueError):
            diagnose([{"distance_m": 0, "z_m": 10}] * 2)

    def test_no_operational_promotion(self):
        r = build({"profiles": {"x": {"points": points([2000, 1980, 1940])}}})
        self.assertEqual(r["summary"]["complete"], 1)
        self.assertIsNone(r["summary"]["operational_skiable_vertical_m"])
