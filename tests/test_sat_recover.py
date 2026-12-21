import unittest
from datetime import datetime, timezone
from scripts.sat_recover import missing, persist


class Store:
    def __init__(self):
        self.items = {}

    def list(self, folder):
        return [k.split("/")[-1] for k in self.items if k.startswith(folder+"/")]

    def stat(self, path):
        return path in self.items

    def put(self, path, data):
        self.items[path] = data

    def get(self, path):
        return self.items[path]


class Recovery(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.now = datetime(2026, 12, 21, 4, 15, tzinfo=timezone.utc)
        self.row = dict(slot_utc=self.now.replace(hour=1,minute=0).isoformat(),
                        mode="historical",paired=True,received_at=None)

    def test_skip_complete_only(self):
        self.store.items["sat/hourly/2026/12/21/02.json"]=b"ok"
        self.store.items["sat/hourly/2026/12/21/03-partial-abc.json"]=b"partial"
        persist(self.store, self.row)
        self.assertEqual([x.hour for x in missing(self.store,self.now)],[0,3])
        self.assertEqual([x.hour for x in missing(self.store,self.now.replace(minute=5))],[0])

    def test_immutable(self):
        persist(self.store,self.row)
        persist(self.store,self.row)
        with self.assertRaises(IOError):
            persist(self.store,dict(self.row,changed=True))
        self.assertEqual(len(self.store.items),1)

    def test_never_claim_reception(self):
        for extra in (dict(mode="live"), dict(received_at="now"), dict(paired=False)):
            with self.assertRaises(ValueError):
                persist(self.store,dict(self.row,**extra))
