import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_wind_prepare as w


def row(speed, direction, unit="m/s"):
    return {"hourly": {"time": ["2026-12-20T01:00"],
                       "wind_speed_10m": [speed], "wind_direction_10m": [direction]},
            "hourly_units": {"wind_speed_10m": unit, "wind_direction_10m": "°"}}


class WindTests(unittest.TestCase):
    def test_exact_unit_conversion_and_sx(self):
        a = w.wind_endpoint(row(36., 0., "km/h"), "ecmwf_ifs025", 0, {"N": 10.})
        self.assertAlmostEqual(a["grid_wind_ms"], 10.)
        self.assertAlmostEqual(a["estimated_asset_wind_ms"], 7.)
        self.assertEqual(a["state"], "CONDITIONAL_SX_ESTIMATE")

    def test_unknown_not_native_fallback(self):
        for r, sx in ((row(5., 0.), {}), (row(5., 90.), {"N": 10.}),
                      (row(5., None), {"N": 10.}), (row(5., 0., "mph"), {"N": 10.}),
                      (row(-1., 0.), {"N": 10.}), (row(5., 0.), {"N": float("nan")})):
            a = w.wind_endpoint(r, "ecmwf_ifs025", 0, sx)
            self.assertEqual(a["state"], "UNKNOWN")
            self.assertIsNone(a["estimated_asset_wind_ms"])

    def test_zero_and_sector_clamp(self):
        a = w.wind_endpoint(row(0., 0.), "ecmwf_ifs025", 0, {"N": 50.})
        self.assertEqual(a["estimated_asset_wind_ms"], 0.)
        self.assertEqual(a["factor"], .5)
        b = w.wind_endpoint(row(4., 270.), "ecmwf_ifs025", 0, {"W": -50.})
        self.assertEqual(b["factor"], 1.5)
        self.assertEqual(b["estimated_asset_wind_ms"], 6.)
