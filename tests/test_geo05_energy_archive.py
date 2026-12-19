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


class EnergyArchiveTests(unittest.TestCase):
    def test_exact_pins(self):
        self.assertEqual(p.ARTIFACTS[17308880737], (50484955862, 1771, "eba806a7f606f0c48ca82ffd9128b223d573acffab6e62bc3fd646b280039175"))
        self.assertEqual(p.ARTIFACTS[17311396163], (50491293112, 9523, "a919ad35a0789c57bfa9636f35e64220c06757e18f436560d76b5d8ca5ef9c3b"))
        self.assertEqual(p.ARTIFACTS[17309782276], (50488304048, 16131, "84a9d2dced4e2ebee8013632250b138622a6d900fce1b172abcce4a1240d5a3b"))
        self.assertEqual(p.ARTIFACTS[17310362284], (50488835120, 3868, "7d21531678c9902f5e9e9b1ef3b4e41b2bcf72d0abdc24c16b4b5013a5bdacb3"))
        self.assertEqual(p.ARTIFACTS[17311240759], (50490786574, 2455, "cd5dbb07ecbb106556f49e24ffdab9e9d2e8d997d9a0a8350b173b83e46ef27a"))

    def test_restore_no_actions_fallback(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("report.json","{}")
        data=buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(Path(d)/"archive")
            for aid in (17308880737,17309782276,17310362284,17311240759,17311396163):
                run,_,_=p.ARTIFACTS[aid]
                with patch.dict(p.ARTIFACTS,{aid:(run,len(data),hashlib.sha256(data).hexdigest())}):
                    p.archive_one(store,aid,download=lambda _:data)
                    out=Path(d)/f"{aid}.zip"
                    self.assertTrue(p.restore_zip(store,aid,out)["readback_verified"])
                    self.assertEqual(out.read_bytes(),data)
                    self.assertEqual(p.archive_one(store,aid,download=lambda _:self.fail("unexpected download"))["status"],"verified_existing")
