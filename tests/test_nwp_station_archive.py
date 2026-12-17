"""A1 archive safety regressions; no network or publication."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import nwp_station_archive as a  # noqa: E402


class Archive(unittest.TestCase):
    def test_strict_ids(self):
        self.assertEqual(a.check_id("12345-1"),"12345-1")
        for value in ("../1","1/2","1-2\n","abc-1"):
            with self.assertRaises(ValueError):
                a.check_id(value)

    def test_original_digest(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"original.json";f.write_bytes(b"{}")
            a.check_original(f,a.p.sha256(b"{}"))
            with self.assertRaises(ValueError):
                a.check_original(f,a.p.sha256(b"[]"))

    def test_package_identity_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"root";root.mkdir();(root/"indice").mkdir()
            (root/"indice"/"123-1.json").write_text(json.dumps({"captura_utc":"2026-12-17T10:00:00Z"}))
            (root/"input.json").write_text("{}")
            t,m=a.arc.empaquetar(root,Path(d)/"out")
            man=json.loads(m.read_bytes());man.update(kind=a.KIND,tag="archivo-a1-2026-12")
            m.write_text(json.dumps(man))
            digest=a.p.sha256(m.read_bytes())
            self.assertEqual(a.local_package(m.parent,"123-1",digest)[0],t)
            with self.assertRaises(ValueError):
                a.local_package(m.parent,"123-1","0"*64)
            t.write_bytes(b"corrupt")
            with self.assertRaises((ValueError, a.arc.tarfile.TarError)):
                a.local_package(m.parent,"123-1",digest)

    def test_release_namespace(self):
        with self.assertRaises(ValueError):
            a.ensure_release("owner/repo","archivo-nwp-2026-12","token")


if __name__=="__main__":
    unittest.main()
