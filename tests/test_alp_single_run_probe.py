import json
import unittest
from datetime import datetime, timedelta, timezone

from alp_single_run_probe import coverage, cycle, cold_windows

UTC = timezone.utc


class ProbeTest(unittest.TestCase):
    def test_threshold_and_discontinuities(self):
        t = datetime(2026, 12, 18, 22, tzinfo=UTC)
        times = [t + timedelta(hours=i) for i in range(10)]
        values = [-4, -4, -4, -4, -2, None, -4, -4, -4, -4]
        self.assertEqual([r["hours"] for r in cold_windows(times, values, -2)], [5, 4])
        self.assertEqual([r["hours"] for r in cold_windows(times, values, -4)], [4, 4])
        self.assertFalse(cold_windows(times[:2] + times[3:5], [-5] * 4, -4))
        self.assertFalse(cold_windows(times[:5], [-5, -5, float("nan"), -5, -5], -4))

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
        self.assertEqual(sum(result["usable_hours_by_pressure_hpa"].values()), 0)
        self.assertEqual(result["future_hours"], 1)
        self.assertEqual(result["known_hours_by_altitude_m"]["2000"], 0)

        for name, value, unit in (("geopotential_height", 2100, "m"),
                                  ("temperature", -6, "°C"), ("relative_humidity", 80, "%")):
            key = name + "_800hPa"
            row["hourly"][key] = [value, value]
            row["hourly_units"][key] = unit
        result = coverage(json.dumps(row).encode(), "icon_eu", datetime(2026, 12, 17, 10, 30, tzinfo=UTC))
        self.assertEqual(result["usable_hours_by_pressure_hpa"]["800"], 1)
        self.assertEqual(result["known_hours_by_altitude_m"]["2000"], 1)


if __name__ == "__main__":
    unittest.main()
