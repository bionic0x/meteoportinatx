import sys
import tempfile
import zipfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_coupled_replay import (
    simulate, interpolate, endpoints, build, LEADS, CYCLE, CELL, ANCHOR, INDEX_ANCHOR, PARAMS,
    verify_atmosphere_zip, digest)

class CoupledReplay(unittest.TestCase):
    def weather(self):
        return {h:(-12.,-15.,800.,3.,4.) for h in LEADS}
    def scenario(self,rad,atm,**kw):
        return simulate(rad,atm,**{"swe":100.,"t0":-10.,"albedo":.8,"coefficient":.002,"dt":300,**kw})
    def test_components_interpolated(self):
        self.assertAlmostEqual(interpolate((-5,-8,800,4,0),(-5,-8,800,-4,0),.5)["wind_ms"],0)
    def test_complete_cold_closure(self):
        r=self.scenario([(0.,250.)]*24,self.weather())
        self.assertTrue(r["complete"])
        self.assertEqual(r["elapsed_seconds"],259200)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0,places=4)
    def test_missing_stops_at_boundary(self):
        a=self.weather()
        del a[9]
        r=self.scenario([(0.,250.)]*24,a)
        self.assertEqual(r["elapsed_seconds"],21600)
        self.assertEqual(r["termination"],"MISSING_ADJACENT_ENDPOINT")
        self.assertFalse(r["complete"])
    def test_missing_initial_no_replay(self):
        a=self.weather()
        del a[0]
        self.assertEqual(self.scenario([(0.,250.)]*24,a)["elapsed_seconds"],0)
    def test_wet_boundary_stops(self):
        r=self.scenario([(800.,350.)]*24,self.weather(),t0=0.,coefficient=0.)
        self.assertEqual(r["termination"],"DRY_PHASE_BOUNDARY_REACHED")
        self.assertEqual(r["elapsed_seconds"],300)
    def test_wrong_identity(self):
        with self.assertRaises(ValueError):
            endpoints({"cycle_utc":"2026-12-19T06:00:00Z"})
    def test_wrong_receipt_digest(self):
        with self.assertRaises(ValueError):
            build(b"{}",b"{}",rad_sha="a"*64,atm_sha="b"*64)
    def test_endpoint_provenance(self):
        fields={}
        values=(270.,265.,80000.,3.,4.)
        for (p,(code,unit,kind,level,lo,hi)),v in zip(PARAMS.items(),values):
            fields[p]={"status":"DECODED","sha256":"a"*64,"decoded":{"sha256":"a"*64,
                "native_cell":CELL,"value":v,"metadata":{"shortName":p,"paramId":code,
                "centre":"ecmf","dataDate":20261218,"dataTime":600,"typeOfLevel":kind,
                "level":level,"stepType":"instant","stepUnits":1,"startStep":0,"endStep":0,"units":unit}}}
        e={"native_cell":CELL,"temporal_support":"instantaneous_endpoint","source_sha256":{k:"a"*64 for k in PARAMS},
           "air_c":270.-273.15,"dewpoint_c":265.-273.15,"pressure_hpa":800.,
           "u10_ms":3.,"v10_ms":4.,"wind_ms":5.}
        r={"schema":"alp-ifs72-atmospheric-endpoints/1","cycle_utc":CYCLE,"native_cell":CELL,"operational":False,
           "anchor":{"status":"VERIFIED","field_sha256":ANCHOR,"index_sha256":INDEX_ANCHOR},
           "leads":{"0":{"index_sha256":"b"*64,"endpoint":e,"fields":fields}}}
        self.assertIn(0,endpoints(r))
        e["air_c"]=1.
        with self.assertRaises(ValueError):
            endpoints(r)

    def test_archive_digest_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raw.zip"
            p.write_bytes(b"not an archive")
            with self.assertRaises(ValueError):
                verify_atmosphere_zip(p,"a"*64)
    def test_duplicate_archive_member_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raw.zip"
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(p,"w") as z:
                    z.writestr("receipt.json","{}")
                    z.writestr("receipt.json","{}")
            with self.assertRaises(ValueError):
                verify_atmosphere_zip(p,digest(p.read_bytes()))
