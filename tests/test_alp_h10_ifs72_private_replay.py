import json
import sys
import tempfile
import unittest
from pathlib import Path
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_private_replay import fresh_decode, PINS, ATMOSPHERE_SHA
from alp_ifs72_atmospheric_endpoints import LEADS, PARAMS, endpoint, CELL
from alp_radiation_preserve import ARTIFACTS


class PrivateCoupledReplay(unittest.TestCase):
    def fixture(self, path):
        leads = {}
        values = dict(zip(PARAMS, (270.,265.,80000.,3.,4.)))
        with zipfile.ZipFile(path, "w") as z:
            for lead in LEADS:
                fields = {}
                for param in PARAMS:
                    d = {"value": values[param], "native_cell": CELL, "sha256": "a"*64}
                    fields[param] = {"status": "DECODED", "decoded": d}
                    z.writestr(f"step{lead}-{param}.grib2", json.dumps(d))
                leads[str(lead)] = {"fields": fields, "endpoint": endpoint(fields)}
        return {"leads": leads}
    def test_exact_pin(self):
        self.assertEqual(ARTIFACTS[PINS["atmosphere"]], (50496607198,66104329,ATMOSPHERE_SHA))
    def test_redecode_all(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"input.zip"
            r = self.fixture(p)
            self.assertEqual(fresh_decode(p,json.dumps(r),decoder=lambda b,_,__:json.loads(b)),125)
    def test_decode_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"input.zip"
            r = self.fixture(p)
            r["leads"]["9"]["fields"]["sp"]["decoded"]["value"] += 1
            with self.assertRaises(ValueError):
                fresh_decode(p,json.dumps(r),decoder=lambda b,_,__:json.loads(b))
    def test_missing_lead(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"input.zip"
            r = self.fixture(p)
            del r["leads"]["0"]
            with self.assertRaises(ValueError):
                fresh_decode(p,json.dumps(r),decoder=lambda b,_,__:json.loads(b))
