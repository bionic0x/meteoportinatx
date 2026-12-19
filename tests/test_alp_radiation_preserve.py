import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_radiation_preserve as p
from archive_store import LocalStore

class PreserveTests(unittest.TestCase):
    def test_roundtrip(self):
        data=b"fixture"
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS,{1:(2,len(data),hashlib.sha256(data).hexdigest())}):
            s=LocalStore(d)
            first=p.preserve(s,1,data)
            second=p.preserve(s,1,data)
            self.assertTrue(first["readback_verified"])
            self.assertEqual(second["status"],"omitido")
    def test_bad_digest(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS,{1:(2,1,"0"*64)}):
            with self.assertRaises(ValueError):
                p.preserve(LocalStore(d),1,b"x")
    def test_unknown_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(KeyError):
                p.preserve(LocalStore(d),-1,b"x")

    def test_existing_copy_never_downloads_expiring_source(self):
        data = b"fixture"
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {1: (2, len(data), hashlib.sha256(data).hexdigest())}):
            s = LocalStore(d)
            p.archive_one(s, 1, download=lambda _: data)
            def forbidden(_):
                raise AssertionError("expired source must not be accessed")
            result = p.archive_one(s, 1, download=forbidden)
            self.assertEqual(result["status"], "verified_existing")
            self.assertTrue(result["readback_verified"])
            s.get = lambda _: b"tampered"
            with self.assertRaises(RuntimeError):
                p.archive_one(s, 1, download=forbidden)

    def test_restore_exact_zip_without_source_or_overwrite(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("receipt.json", "{}")
        data = buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(p.ARTIFACTS, {1: (2, len(data), hashlib.sha256(data).hexdigest())}):
            s = LocalStore(Path(d) / "archive")
            p.archive_one(s, 1, download=lambda _: data)
            target = Path(d) / "restored.zip"
            receipt = p.restore_zip(s, 1, target)
            self.assertTrue(receipt["readback_verified"])
            self.assertEqual(target.read_bytes(), data)
            with self.assertRaises(FileExistsError):
                p.restore_zip(s, 1, target)
            s.get = lambda _: b"bad"
            bad = Path(d) / "bad.zip"
            with self.assertRaises(RuntimeError):
                p.restore_zip(s, 1, bad)
            self.assertFalse(bad.exists())
