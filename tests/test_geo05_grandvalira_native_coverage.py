import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_native_coverage import verify_plan, sha, missing_reason, sample_column  # noqa: E402


class CoverageTests(unittest.TestCase):
    def test_hash_and_inventory(self):
        plan = {"samples":[{"id":"a","z_m":2200,"cell":"x"}],
                "cells":{"x":{"lat":42.56,"lon":1.64}}}
        raw=json.dumps(plan).encode()
        receipt={"plan_sha256":sha(raw),"cells":{"x":[42.56,1.64,1]}}
        self.assertEqual(len(verify_plan(raw,receipt)["x"]),1)
        receipt["cells"]["x"][2]=2
        with self.assertRaises(ValueError):
            verify_plan(raw,receipt)
        receipt["plan_sha256"]="wrong"
        with self.assertRaises(ValueError):
            verify_plan(raw,receipt)

    def test_unknown_reasons(self):
        pts=[(2000,-3,-5,800,"surface"),(3500,-9,-11,650,"650")]
        self.assertEqual(missing_reason([],2300),"no_anchored_column")
        self.assertEqual(missing_reason(pts,1900),"below_surface")
        self.assertEqual(missing_reason(pts,3600),"above_profile")

    def test_unanchored_pressure_level_rejected(self):
        row={"elevation":1500,"hourly":{"time":["2026-12-18T16:00"],
             "temperature_850hPa":[-3],"relative_humidity_850hPa":[80],
             "geopotential_height_850hPa":[2000]},
             "hourly_units":{"temperature_850hPa":"°C","relative_humidity_850hPa":"%",
             "geopotential_height_850hPa":"m"}}
        self.assertEqual(sample_column(row,"icon_eu",0),[])
