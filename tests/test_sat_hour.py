import json
import unittest
from scripts.sat_hour import combine, persist
from scripts.archive_store import LocalStore
from tempfile import TemporaryDirectory


class Hourly(unittest.TestCase):
    def setUp(self):
        self.li = dict(through="2026-01-01T00:00:00+00:00", state="FRESH", errors=0)
        self.fci = dict(through="2026-01-01T00:00:10",
                        regions={k:dict(valid_fraction=1) for k in ("pirineo","portinatx")})
        self.now = 1767225660

    def test_partial(self):
        self.assertFalse(combine(self.li,{},self.now)["paired"])
        self.assertFalse(combine(self.li,self.fci,self.now+1500)["paired"])
        self.li["state"]="PARTIAL"
        self.assertFalse(combine(self.li,self.fci,self.now)["paired"])

    def test_idempotent(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store=LocalStore(tmp.name)
        for change, expected in ((0,"verified"),(1,"existing")):
            data=json.dumps(combine(self.li,self.fci,self.now+change)).encode()
            self.assertEqual(persist(store,data),expected)
        self.assertEqual(persist(store,json.dumps(combine(self.li,{},self.now)).encode()),"verified")
