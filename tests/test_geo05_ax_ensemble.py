"""Ax ensemble: retain partial members and reject unsupported events."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_ensemble as ae  # noqa: E402


class AxEnsemble(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 17, 17, tzinfo=timezone.utc)
        self.times = [(start + timedelta(hours=i)).isoformat() for i in range(16)]
        self.point = {"elevation": 1800}

    def payload(self, cold=6, warm=2, missing=2):
        h = {"time": self.times}
        for i in range(1, cold + warm + missing + 1):
            t = -8 if i <= cold else 5
            h[f"temperature_2m_member{i:02d}"] = [t] * 16
            if i <= cold + warm:
                h[f"dew_point_2m_member{i:02d}"] = [t - 1] * 16
        return {"hourly": h}

    def test_missing_members_are_bounds_not_negative_votes(self):
        r = ae.summarize(self.payload(), "ecmwf_ifs025_ensemble", self.point, self.times)
        event = r["2026-12-17"]["-4"]
        self.assertEqual(event["n_members"], 10)
        self.assertEqual(event["n_unknown"], 2)
        self.assertIsNone(event["fraction"])
        self.assertAlmostEqual(event["fraction_lower"], .6)
        self.assertAlmostEqual(event["fraction_upper"], .8)

    def test_complete_members_and_minimum_support(self):
        r = ae.summarize(self.payload(6, 4, 0), "model", self.point, self.times)
        self.assertAlmostEqual(r["2026-12-17"]["-4"]["fraction"], .6)
        r = ae.summarize(self.payload(6, 2, 0), "model", self.point, self.times)
        self.assertIsNone(r["2026-12-17"]["-4"]["fraction_lower"])

    def test_relative_humidity_fallback(self):
        td, source = ae.member_dew(-5, None, 80)
        self.assertEqual(source, "derived_RH")
        self.assertLess(td, -5)
        self.assertEqual(ae.member_dew(-5, -6, 80), (-6, "native"))
        self.assertEqual(ae.member_dew(-5, None, 110), (None, "UNKNOWN"))
        self.assertEqual(ae.member_dew(-5, -4, 80), (None, "UNKNOWN"))

    def test_duplicate_times_rejected(self):
        row = self.payload()
        row["hourly"]["time"] = [self.times[0]] * 16
        with self.assertRaises(ValueError):
            ae.summarize(row, "model", self.point, self.times)

    def test_grouping_conserves_ids(self):
        assets = [{"id": str(i), "lat": 42.7, "lon": 1.8, "z": z}
                  for i, z in enumerate([1400, 1499, 1500, 1599])]
        groups = ae.group_assets(assets)
        self.assertEqual(len(groups), 2)
        self.assertEqual(sorted(a for g in groups for a in g["assets"]), ["0", "1", "2", "3"])
        self.assertTrue(all(g["max_elevation_difference_m"] < 100 for g in groups))


if __name__ == "__main__":
    unittest.main()
