import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_refresh import fresh,pack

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
