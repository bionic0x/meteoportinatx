import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_radiation_preserve as p
from archive_store import LocalStore


class WetEvidenceArchiveTests(unittest.TestCase):
    def test_exact_pins(self):
        self.assertEqual(p.ARTIFACTS[17311742819], (50493768033, 110136, "3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9"))
        self.assertEqual(p.ARTIFACTS[17312085452], (50493043291, 51242, "bbc4ca45cd701ba9290d2d0243877d3f1e2b6e03e367c9b605f94f30cd47b3cb"))
        self.assertEqual(p.ARTIFACTS[17310724176], (50492053038, 4407, "eae4a9f410fd4832269ef56dff36cde82c9f9012d2c73603e999dd749b19b0f8"))
        self.assertEqual(p.ARTIFACTS[17311806206], (50492510344, 3122, "61231a0e641d1c49df6027e0d07497783ade07045dffa5be75c3376e9ca1f07e"))
        self.assertEqual(p.ARTIFACTS[17311481752], (50491804491, 7985, "19b57a0c57836f9681568d8e805d1641e8694411d45988c56e4c37de5d35eeeb"))

    def test_independent_readback_and_restore(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("report.json","{}")
        data=buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(Path(d)/"archive")
            for aid in (17311742819,17312085452,17310724176,17311806206,17311481752):
                run,_,_=p.ARTIFACTS[aid]
                with patch.dict(p.ARTIFACTS,{aid:(run,len(data),hashlib.sha256(data).hexdigest())}):
                    self.assertTrue(p.archive_one(store,aid,download=lambda _:data)["readback_verified"])
                    out=Path(d)/f"{aid}.zip"
                    self.assertTrue(p.restore_zip(store,aid,out)["readback_verified"])
                    self.assertEqual(out.read_bytes(),data)
                    self.assertEqual(p.archive_one(store,aid,download=lambda _:self.fail("unexpected download"))["status"],"verified_existing")
