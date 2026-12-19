"""Fail-closed tests for the exact regional archive preservation."""
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import regional_grid_prospective_preserve as p
from archive_store import LocalStore

class PreserveTests(unittest.TestCase):
    def test_bad_zip_rejected(self):
        with self.assertRaises(ValueError):
            p.verify_zip(b"bad")
    def test_bad_zip_never_stored(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            with self.assertRaises(ValueError):
                p.preserve(store,b"bad")
            self.assertEqual(list(Path(d).iterdir()),[])
    def test_unknown_quota_blocks(self):
        with patch.object(p,"verify_zip",return_value={}):
            with tempfile.TemporaryDirectory() as d:
                store=LocalStore(d)
                with patch.object(store,"quota",return_value=None):
                    with self.assertRaises(ValueError):
                        p.preserve(store,b"synthetic")
                self.assertEqual(list(Path(d).iterdir()),[])
    def test_readback_mismatch_blocks(self):
        raw=b"synthetic"
        with patch.object(p,"verify_zip",return_value={}),patch.object(p,"SHA",p.digest(raw)),patch.object(p,"SIZE",len(raw)):
            with tempfile.TemporaryDirectory() as d:
                store=LocalStore(d)
                with patch.object(store,"quota",return_value={"libre_bytes":2_000_000_000}),patch.object(store,"get",return_value=b"other"):
                    with self.assertRaises(ValueError):
                        p.preserve(store,raw)
    def test_local_readback_is_not_drive(self):
        raw=b"synthetic"
        with patch.object(p,"verify_zip",return_value={}),patch.object(p,"SHA",p.digest(raw)),patch.object(p,"SIZE",len(raw)):
            with tempfile.TemporaryDirectory() as d:
                store=LocalStore(d)
                with patch.object(store,"quota",return_value={"libre_bytes":2_000_000_000}):
                    result=p.preserve(store,raw)
                self.assertTrue(result["readback_verified"])
                self.assertFalse(result["durable_remote_store_verified"])

if __name__=="__main__":
    unittest.main()
