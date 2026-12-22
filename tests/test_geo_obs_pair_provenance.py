"""Synthetic provenance tests; never use private MEDSEA profiles in public CI."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo_obs_72_pair_provenance as p


class Provenance(unittest.TestCase):
    def header(self):
        return dict(zip(p.KEYS,("Model A","20260101","forecast","daily_mean","Lab","CF-1.8")))

    def test_equal_is_not_cycle_proof(self):
        a=self.header()
        x=p.metadata(a,a)
        self.assertEqual(x["status"],"UNRESOLVED_CYCLE")
        self.assertFalse(x["same_cycle_verified"])
        self.assertFalse(x["operational"])

    def test_mismatch(self):
        a,b=self.header(),self.header()
        b.update(source="Model B",bulletin_date="20260102")
        x=p.metadata(a,b)
        self.assertEqual(x["status"],"DECLARED_METADATA_MISMATCH")
        self.assertEqual(x["differences"],["source","bulletin_date"])
        self.assertFalse(x["calibration_eligible"])

    def test_missing(self):
        a,b=self.header(),self.header()
        del b["source"]
        x=p.metadata(a,b)
        self.assertEqual(x["missing"],["source"])
        self.assertFalse(x["physical_validation"])

    def test_byte_metadata(self):
        a,b=self.header(),self.header()
        b["source"]=b" Model A "
        self.assertEqual(p.metadata(a,b)["differences"],[])

    def test_corrupt_sha(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"test.nc"
            a.write_bytes(b"synthetic")
            with self.assertRaises(ValueError):
                p.verify(a,"0"*64)
            self.assertEqual(p.verify(a,hashlib.sha256(b"synthetic").hexdigest()),b"synthetic")

    def test_empty(self):
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/"test.nc"
            a.touch()
            with self.assertRaises(ValueError):
                p.verify(a,hashlib.sha256(b"").hexdigest())

    def test_bad_digest(self):
        with self.assertRaises(ValueError):
            p.verify(Path("not-read"),"not-a-sha")


if __name__=="__main__":
    unittest.main()
