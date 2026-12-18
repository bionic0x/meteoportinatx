import json
import unittest
from datetime import datetime, timedelta, timezone

from alp_single_run_probe import coverage, cycle

UTC = timezone.utc


class ProbeTest(unittest.TestCase):
    def test_cycle_rejects_stale(self):
        n = datetime(2026, 12, 17, tzinfo=UTC)
        raw = json.dumps({"last_run_initialisation_time": (n - timedelta(hours=40)).timestamp()}).encode()
        with self.assertRaises(ValueError):
            cycle(raw, n)

    def test_future_only_and_missing_vertical_coverage(self):
        row = {"elevation": 1600, "utc_offset_seconds": 0,
               "hourly": {"time": ["2026-12-17T10:00", "2026-12-17T11:00"],
                          "temperature_2m": [-2, -2], "dew_point_2m": [-5, -5],
                          "surface_pressure": [830, 830]},
               "hourly_units": {"temperature_2m": "°C", "dew_point_2m": "°C", "surface_pressure": "hPa"}}
        result = coverage(json.dumps(row).encode(), "icon_eu", datetime(2026, 12, 17, 10, 30, tzinfo=UTC))
        self.assertEqual(result["future_hours"], 1)
        self.assertEqual(result["known_hours_by_altitude_m"]["2000"], 0)


if __name__ == "__main__":
    unittest.main()
