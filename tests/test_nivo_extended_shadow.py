import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nivo_extended_shadow import (bulletin_inventory, climatology, community_gate,
                                  drift_step, opportunity, ros_interval, surface_state)


class NivoExtended(unittest.TestCase):
    def test_drift(self):
        r = drift_step({"a": 2, "b": 0, "c": 0}, {"a": 2, "b": 1, "c": 4},
                       [("a", "b", 3), ("a", "c", 1)], 2)
        self.assertAlmostEqual(r["mass_error_kg"], 0)
        self.assertEqual(r["swe_kg_m2"], {"a": 0, "b": 3, "c": .25})

    def test_ros(self):
        self.assertEqual(ros_interval(40, 5, 2, exact_support=True,
                                      phase_verified=True)["rain_heat_j_m2"], 41860)
        self.assertEqual(ros_interval(40, 5, 2, exact_support=False,
                                      phase_verified=True)["status"], "UNKNOWN")

    def test_surface(self):
        self.assertEqual(surface_state(0, .1, refrozen=False, recent_snow=False,
                                       grooming_known=False)["state"], "WET_HIGH_LWC")
        self.assertIsNone(surface_state(-4, 0, refrozen=True, recent_snow=False,
                                       grooming_known=True)["ski_quality"])

    def test_community(self):
        self.assertEqual(community_gate({}), "UNKNOWN")

    def test_climate(self):
        row = dict(source_version="x", massif=74, elevation_m=2100, aspect_deg=-1,
                   slope_deg=0, variable="SWE", unit="mm", period="P1", year=2000, value=20)
        result = climatology([row, dict(row, year=2001, value=40)], [2000, 2001, 2002])[0]
        self.assertAlmostEqual(result["coverage"], 2/3)
        self.assertEqual(result["p50"], 30)

    def test_opportunity(self):
        rows = [dict(start="2026-01-01T00:00:00Z", end="2026-01-01T01:00:00Z", tw_c=-5),
                dict(start="2026-01-01T02:00:00Z", end="2026-01-01T03:00:00Z", tw_c=-3)]
        self.assertEqual(opportunity(rows, -4)["eligible_hours"], 1)
        self.assertEqual(opportunity(rows, -4, delta_tw_c=2)["eligible_hours"], 0)
        self.assertEqual(opportunity(rows, -4)["planned_hours"], 3)

    def test_bulletin(self):
        b = dict(bulletinID="test", publicationTime="2026-01-01T00:00:00Z",
                 validTime=dict(startTime="2026-01-01T06:00:00Z", endTime="2026-01-02T06:00:00Z"),
                 source={"provider": "synthetic"}, regions=[{"regionID": "test"}],
                 dangerRatings=[{"mainValue": "moderate"}])
        r = bulletin_inventory({"bulletins": [b]}, "a"*64, "2026-01-01T12:00:00Z")[0]
        self.assertFalse(r["operational"])
        self.assertEqual(r["danger_ratings"], b["dangerRatings"])
        with self.assertRaises(ValueError):
            bulletin_inventory({"bulletins": [b, b]}, "a"*64, "2026-01-01T12:00:00Z")


if __name__ == "__main__":
    unittest.main()
