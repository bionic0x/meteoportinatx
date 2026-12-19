import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_cold_pool as c


def fixture():
    row = {"valid_utc": "2026-12-20T01:00:00+00:00", "raw_t_c": -1.,
           "fixed_t_c": -2., "vertical_t_c": -2., "vertical_state": "VALID",
           "vertical_td_c": -4., "vertical_p_hpa": 850., "forecast_asset_wind_ms": 1.}
    return {"schema": "alp-rc4-cold-pool-input/1", "model": "ecmwf_ifs025",
            "station": "fixture", "cycle_utc": "2026-12-19T18:00:00+00:00",
            "captured_utc": "2026-12-19T21:00:00+00:00", "lat": 42.5, "lon": 2.,
            "tpi_m": -100., "source_sha256": "a"*64, "terrain_sha256": "b"*64,
            "wind_source_sha256": "c"*64,
            "endpoints": [row, {**row, "valid_utc": "2026-12-20T02:00:00+00:00"}]}


class ColdPoolTests(unittest.TestCase):
    def test_existing_kernel_and_frozen_identity(self):
        p = fixture()
        r = c.freeze(p)
        self.assertEqual(r["state"], "SHADOW_CANDIDATE")
        self.assertEqual(r["temperature_variants"]["cold_pool"], -3.)
        self.assertEqual(r["temperature_variants"]["cold_pool_strong_sensitivity"], -4.)
        self.assertEqual(r["input_sha256"], c.sha(p))
        self.assertFalse(r["publication_attested"])
        self.assertFalse(r["skill_verified"])

    def test_day_or_windy_is_neutral(self):
        p = fixture()
        for row in p["endpoints"]:
            row["forecast_asset_wind_ms"] = 8.
        self.assertEqual(c.freeze(p)["temperature_variants"]["cold_pool"], -2.)
        p = fixture()
        p["endpoints"][0]["valid_utc"] = "2026-12-20T12:00:00+00:00"
        p["endpoints"][1]["valid_utc"] = "2026-12-20T13:00:00+00:00"
        self.assertEqual(c.freeze(p)["temperature_variants"]["cold_pool"], -2.)

    def test_missing_wind_profile_or_terrain_never_neutralizes(self):
        for key in ("forecast_asset_wind_ms", "vertical_state", "raw_t_c"):
            p = fixture()
            p["endpoints"][0][key] = None
            self.assertEqual(c.freeze(p)["state"], "UNKNOWN")
        p = fixture()
        p["tpi_m"] = None
        self.assertIsNone(c.freeze(p)["temperature_variants"])

    def test_tw_requires_pressure_and_dewpoint(self):
        p = fixture()
        p["endpoints"][0]["vertical_p_hpa"] = None
        r = c.freeze(p)
        self.assertEqual(r["state"], "SHADOW_CANDIDATE")
        self.assertIsNone(r["wet_bulb_sensitivity"])

    def test_no_observations_or_hindsight_inputs(self):
        p = fixture()
        q = copy.deepcopy(p)
        q["observed_temperature"] = 3
        with self.assertRaises(ValueError):
            c.freeze(q)
        p["captured_utc"] = "2026-12-20T01:00:00+00:00"
        with self.assertRaises(ValueError):
            c.freeze(p)
