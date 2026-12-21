"""No data downloads or credentials. Real ecCodes sample in dedicated CI."""
from datetime import datetime, timedelta, timezone
import sys
import io
import zipfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import cds_semantic_qc as q


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2025,10,1,1,tzinfo=timezone.utc)
        self.req={"year":"2025","month":"10","day":["01"],"time":["01:00"],
                  "variable":["total_precipitation"],"area":[39.5,1,38.7,2]}
        self.record={"param":228,"unit":"m","ref":self.t-timedelta(hours=1),"valid":self.t,
                     "start":0,"end":1,"kind":"accum","coords":sorted(q.grid()),
                     "land":{(39.0,1.5):.001}}

    def test_support(self):
        self.assertEqual(q.support(self.t-timedelta(hours=1),self.t,0,1,"accum",228),
                         "DOCUMENTED_ACCUMULATION")
        t=self.t+timedelta(hours=1)
        self.assertEqual(q.support(self.t-timedelta(hours=1),t,1,2,"accum",228),
                         "ACCUMULATION_HEADER_CONFLICT")

    def test_midnight(self):
        end=self.t.replace(hour=0)+timedelta(days=1)
        self.assertEqual(q.support(end-timedelta(days=1),end,0,24,"accum",228),
                         "DOCUMENTED_ACCUMULATION")

    def test_no_promotion(self):
        r=q.audit_records([self.record],self.req)
        self.assertEqual(r["fields"],1)
        self.assertFalse(r["operational"])
        self.assertEqual(r["support_conflicts"],0)
        r=q.audit_records([{**self.record,"unit":"mm"}],self.req)
        self.assertEqual(r["state"],"HEADER_OR_UNIT_CONFLICT")

    def test_incomplete_duplicate(self):
        for rows in ([],[self.record,self.record]):
            with self.assertRaises(ValueError):
                q.audit_records(rows,self.req)

    def test_units(self):
        self.assertTrue(q.unit_ok(167,"K"))
        self.assertFalse(q.unit_ok(167,"C"))
        self.assertTrue(q.unit_ok(228251,"m"))
        self.assertFalse(q.unit_ok(228,"mm"))

    def test_private_readback_stage(self):
        class Store:
            def stat(self, path):
                return None
        progress = {}
        with self.assertRaises(ValueError):
            q.read_private_bundle(Store(), progress)
        self.assertEqual(progress, {"stage":"DRIVE_LOOKUP","reason":"BUNDLE_NOT_VISIBLE"})

    def test_private_readback_integrity(self):
        class Store:
            def stat(self, path):
                return {"size": 1, "sha256": q.cds.digest(b"x")}
            def get(self, path):
                return b"y"
        progress = {}
        with self.assertRaises(ValueError):
            q.read_private_bundle(Store(), progress)
        self.assertEqual(progress["reason"], "BUNDLE_INTEGRITY_MISMATCH")

    def test_incomplete_bundle_rejected(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            for i in range(7):
                for suffix in (".grib.bin",".receipt.json",".grib.sha256.bin"):
                    z.writestr(f"ALICE_ERA5L_{i}"+suffix,b"x")
        with self.assertRaises(ValueError):
            q.audit_bundle(buf.getvalue())

    def test_eccodes_library(self):
        try:
            import eccodes as ec
        except ImportError:
            self.skipTest("ecCodes optional outside dedicated CI")
        gid=ec.codes_grib_new_from_samples("regular_ll_sfc_grib1")
        try:
            raw=ec.codes_get_message(gid)
            self.assertTrue(raw.startswith(b"GRIB"))
            self.assertEqual(ec.codes_get(gid,"edition"),1)
        finally:
            ec.codes_release(gid)
        self.assertGreater(len(raw),12)


if __name__=="__main__":
    unittest.main()
