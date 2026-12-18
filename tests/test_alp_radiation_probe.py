import json
import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_probe import FIELDS,inspect,request_url

class ProbeTests(unittest.TestCase):
    def fixture(self):
        return {"utc_offset_seconds":0,"hourly_units":dict(FIELDS),
                "hourly":{"time":["2026-12-18T00:00","2026-12-18T01:00"],
                          **{k:[0,1] for k in FIELDS}}}
    def inspect(self,r):
        return inspect(json.dumps(r).encode())
    def test_complete(self):
        r=self.inspect(self.fixture())
        self.assertEqual(r["coverage"]["shortwave_radiation"]["state"],"COMPLETE")
        self.assertFalse(r["energy_forcing_ready"])
    def test_missing(self):
        r=self.fixture()
        del r["hourly"]["shortwave_radiation"]
        self.assertEqual(self.inspect(r)["coverage"]["shortwave_radiation"]["state"],"ABSENT")
    def test_partial(self):
        r=self.fixture()
        r["hourly"]["direct_radiation"]=[0,None]
        self.assertEqual(self.inspect(r)["coverage"]["direct_radiation"]["valid_hours"],1)
    def test_unit(self):
        r=self.fixture()
        r["hourly_units"]["wind_speed_10m"]="km/h"
        self.assertEqual(self.inspect(r)["coverage"]["wind_speed_10m"]["state"],"UNIT_MISMATCH")
    def test_gap(self):
        r=self.fixture()
        r["hourly"]["time"][1]="2026-12-18T02:00"
        with self.assertRaises(ValueError):
            self.inspect(r)
    def test_request(self):
        q=parse_qs(urlsplit(request_url("icon_eu",42.4,1.9,2000,3)).query)
        self.assertEqual(q["wind_speed_unit"],["ms"])
        self.assertNotIn("terrestrial_radiation",q["hourly"][0])
