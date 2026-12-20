import json
import sys
import tempfile
import unittest
from pathlib import Path
import zipfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_private_replay import fresh_decode, PINS, ATMOSPHERE_SHA, build_replays
from alp_ifs72_atmospheric_endpoints import LEADS, PARAMS, endpoint, CELL
from alp_radiation_preserve import ARTIFACTS
from alp_h10_ifs72_coupled_replay import digest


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

    def test_both_replays_share_verified_forcing(self):
        restores = [{"readback_verified": True} for _ in range(4)]
        rad, atm = b"radiation", b"atmosphere"
        with patch("alp_h10_ifs72_private_replay.build", return_value={}) as dry, patch(
                "alp_h10_ifs72_private_replay.build_wet", return_value={}) as wet:
            a, b = build_replays(rad, atm, restores, 125)
            dry.assert_called_once_with(rad, atm, rad_sha=digest(rad), atm_sha=digest(atm))
            wet.assert_called_once_with(rad, atm, rad_sha=digest(rad))
            self.assertEqual(a["restored_archives"], b["restored_archives"])
            self.assertEqual(b["fresh_atmosphere_fields"], 125)
    def test_incomplete_private_verification_rejected(self):
        with self.assertRaises(ValueError):
            build_replays(b"rad", b"atm", [], 125)
