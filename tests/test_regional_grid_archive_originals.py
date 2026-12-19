import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import regional_grid_archive_originals as r
from archive_store import LocalStore


class OriginalArchiveTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(len(r.PINS), 14)
        self.assertEqual(sum(v[1] for v in r.PINS.values()), 295979559)
        self.assertEqual(sum(v[4] == "2027-01-02" for v in r.PINS.values()), 8)
        self.assertTrue(r.path_for(r.prospective.ARTIFACT).startswith("regional/prospective/"))

    def test_roundtrip_and_idempotence(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("source.json", "{}")
        raw = b.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.dict(r.PINS, {
                1:(2,len(raw),hashlib.sha256(raw).hexdigest(),"fixture","2027-01-02")}):
            store = LocalStore(Path(d))
            with patch.object(store, "quota", return_value={"libre_bytes": 2*r.RESERVE}):
                self.assertTrue(r.preserve_one(store,1,lambda _:raw)["readback_verified"])
            self.assertEqual(r.preserve_one(store,1,lambda _:self.fail("network"))["status"],
                             "verified_existing")
            target = Path(d)/"restored.zip"
            r.restore(store,1,target)
            self.assertEqual(target.read_bytes(),raw)
            with self.assertRaises(FileExistsError):
                r.restore(store,1,target)

    def test_unknown_quota_before_download(self):
        with tempfile.TemporaryDirectory() as d:
            store = LocalStore(Path(d))
            with patch.object(store,"quota",return_value=None):
                with self.assertRaises(RuntimeError):
                    r.preserve_one(store,next(iter(r.PINS)),lambda _:self.fail("network"))

    def test_reject_unsafe_and_wrong_hash(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("../bad","x")
        raw = b.getvalue()
        with patch.dict(r.PINS,{1:(2,len(raw),hashlib.sha256(raw).hexdigest(),"fixture","2027-01-02")}):
            with self.assertRaises(ValueError):
                r.verify(1,raw)
            with self.assertRaises(ValueError):
                r.verify(1,b"bad")
