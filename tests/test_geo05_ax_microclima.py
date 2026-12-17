"""Ax E3 time alignment and missing evidence regression tests."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_microclima as ax  # noqa: E402


class AxMicroclimate(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 17, 17, tzinfo=timezone.utc)
        self.times = [(self.start + timedelta(hours=i)).isoformat() for i in range(16)]

    def test_alignment_preserves_gaps_and_missing_fields(self):
        row = {"elevation": 1600, "hourly": {"time": [self.times[1], self.times[3]],
                                             "temperature_2m": [-3, -5]}}
        h = ax.normalize(row, self.times)["hourly"]
        self.assertEqual(h["temperature_2m"][:5], [None, -3, None, -5, None])
        self.assertEqual(h["dew_point_2m"], [None] * 16)
        self.assertIsNone(ax.normalize({"elevation": 1600, "hourly": {"time": ["invalid"]}}, self.times))

    def test_duplicate_source_times_rejected(self):
        row = {"elevation": 1600, "hourly": {"time": [self.times[0]] * 2}}
        self.assertIsNone(ax.normalize(row, self.times))

    def test_night_event_and_unknown(self):
        key = "2026-12-17"
        self.assertTrue(ax.night_windows(self.times, [-5] * 4 + [None] * 12, -4)[key]["event"])
        self.assertIsNone(ax.night_windows(self.times, [-5] * 3 + [None] + [-5] * 3 + [0] * 9, -4)[key]["event"])
        self.assertFalse(ax.night_windows(self.times, [0] * 16, -4)[key]["event"])
        self.assertIsNone(ax.night_windows(self.times[:4], [0] * 4, -4)[key]["event"])
        with self.assertRaises(ValueError):
            ax.night_windows(self.times[:2] + self.times[3:], [-5] * 15, -4)

    def test_surface_anchor_required(self):
        a = {"id": "test", "lat": 42.7, "lon": 1.8, "z": 2100, "_celda": 0, "sx": {}, "tpi": 0}
        h = {"time": self.times, "temperature_2m": [None] * 16, "dew_point_2m": [None] * 16,
             "geopotential_height_850hPa": [2000] * 16, "temperature_850hPa": [-5] * 16,
             "relative_humidity_850hPa": [80] * 16, "geopotential_height_800hPa": [2500] * 16,
             "temperature_800hPa": [-7] * 16, "relative_humidity_800hPa": [80] * 16}
        loc = ax.normalize({"elevation": 1500, "hourly": h}, self.times)
        res = ax.diagnose([a], {"test": [loc]}, self.times)[0]
        self.assertEqual(res["tw_median_c"], [None] * 16)
        self.assertIsNone(res["nights"]["2026-12-17"]["-4"]["deterministic_agreement"])


if __name__ == "__main__":
    unittest.main()
