import sys
import unittest
import tempfile
from unittest import mock
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_refresh import fresh,pack,select_eligible_archive

NOW=datetime(2026,12,17,10,tzinfo=timezone.utc)


class TestAlpRefresh(unittest.TestCase):
    def fixture(self):
        meta={"cycle":"2026-12-17T00:00:00Z","capture":"2026-12-17T06:00:00Z",
              "downloaded_at":"2026-12-17T06:05:00Z","model":"test"}
        return {"generated_at":"2026-12-17T09:00:00Z","last_hour_utc":"2026-12-27T09:00:00Z",
                "profiles":[{**meta,"stations":{d:[{"blocks":[{"known_hours":24}]}] for d in ("masella","la-molina")}}],
                "ensembles":[{**meta,"points":{d+":"+l:{"blocks":[{"complete_members":31}]} for d in ("masella","la_molina") for l in ("base","upper")}}]}

    def test_fresh(self):
        self.assertFalse(fresh(self.fixture(),NOW)["operational_release_ready"])

    def test_stale(self):
        f=self.fixture()
        f["generated_at"]="2026-12-16T09:00:00Z"
        with self.assertRaises(ValueError):
            fresh(f,NOW)

    def test_missing_coverage(self):
        f=self.fixture()
        f["profiles"][0]["stations"]["masella"]=[]
        with self.assertRaises(ValueError):
            fresh(f,NOW)

    def test_future_download(self):
        f=self.fixture()
        f["ensembles"][0]["downloaded_at"]="2026-12-17T11:00:00Z"
        with self.assertRaises(ValueError):
            fresh(f,NOW)

    def test_deterministic_zip(self):
        self.assertEqual(pack({"b":b"2","a":b"1"}),pack({"a":b"1","b":b"2"}))

    def test_isolated_bounded_fallback(self):
        captures=[{"marca":m} for m in
                  ("20261217T102400Z","20261217T132818Z","20261217T152402Z")]
        seen=[]
        def recover(repo,dest,token,marca=None):
            seen.append((marca,str(dest)))
            return {"recuperadas":[marca],"rechazadas":[],"conflictos":[],
                    "ficheros_nuevos":1}
        def probe(root):
            if "20261217T152402Z" in str(root):
                raise ValueError("models 0")
            return {"verified":True}
        with tempfile.TemporaryDirectory() as d:
            with mock.patch("nwp_archivo_release.listar",return_value=(captures,[])):
                with mock.patch("nwp_archivo_release.recuperar",side_effect=recover):
                    selected,mark,outcome,attempts=select_eligible_archive(
                        Path(d),"o/r","synthetic-token",probe)
        self.assertEqual(mark,"20261217T132818Z")
        self.assertEqual(outcome,{"verified":True})
        self.assertEqual([x[0] for x in seen],
                         ["20261217T152402Z","20261217T132818Z"])
        self.assertNotEqual(seen[0][1],seen[1][1])
        self.assertEqual(attempts[0]["status"],"REJECTED_PROBE")
        self.assertEqual(attempts[-1]["status"],"ACCEPTED")

    def test_missing_coverage_aborts_without_archive_output(self):
        captures=[{"marca":"20261217T152402Z"}]
        with tempfile.TemporaryDirectory() as d:
            with mock.patch("nwp_archivo_release.listar",return_value=(captures,[])):
                with mock.patch("nwp_archivo_release.recuperar",return_value={
                    "recuperadas":["20261217T152402Z"],"rechazadas":[],
                    "conflictos":[],"ficheros_nuevos":1}):
                    with self.assertRaisesRegex(ValueError,"no coherent, fresh"):
                        select_eligible_archive(Path(d),"o/r","synthetic-token",lambda _: None)
        with self.assertRaises(PermissionError):
            select_eligible_archive(Path("."),"o/r",None,lambda _: True)
