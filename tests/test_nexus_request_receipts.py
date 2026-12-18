import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nexus_request_receipts as n
from archive_store import LocalStore, Conflict


class TestRequestReceipts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.log = self.root / "audit.jsonl"
        self.host = "api.open-meteo.com"
        self.hour = "2026-12-18T12"
        self.commit = "a" * 40
        self.store = LocalStore(self.root)
        self.store.quota = lambda: {"libre_bytes": 2_000_000_000}
        self.args = ("alp-operate", "100", "1", self.commit)

    def write(self, count=3):
        row = {"process": "private-path", "hosts": {self.host: count},
               "hours_utc": {self.hour: {self.host: count}}, "url": "secret"}
        self.log.write_text(json.dumps(row) + "\n")

    def test_roundtrip_idempotent(self):
        self.write()
        first = n.persist(self.store, self.log, *self.args)
        self.assertEqual(first, n.persist(self.store, self.log, *self.args))
        self.assertTrue(first["readback_verified"])
        self.assertFalse(first["global_budget_verified"])
        raw = self.store.get(n.identity(*self.args[:3]))
        self.assertNotIn(b"secret", raw)
        self.assertNotIn(b"private-path", raw)
        self.assertEqual(json.loads(raw)["hours_utc"], {self.hour: {self.host: 3}})
        self.write(4)
        with self.assertRaises(Conflict):
            n.persist(self.store, self.log, *self.args)

    def test_missing_is_unknown_not_zero(self):
        r = n.persist(self.store, self.log, *self.args)
        self.assertEqual(r["state"], "UNKNOWN")
        self.assertEqual(json.loads(self.store.get(n.identity(*self.args[:3])))["hours_utc"], {})

    def test_invalid_rows_and_private_host(self):
        self.write()
        with self.log.open("a") as f:
            f.write(json.dumps({"hosts": {"oauth2.googleapis.com": 2},
                                "hours_utc": {self.hour: {"oauth2.googleapis.com": 2}}})+"\n")
            f.write("not json\n")
            f.write(json.dumps({"hosts": {self.host: 10}, "hours_utc": {self.hour: {self.host: 1}}})+"\n")
        r = n.receipt(self.log, *self.args)
        self.assertEqual(r["state"], "PARTIAL")
        self.assertEqual(r["invalid_rows"], 3)
        self.assertEqual(r["hours_utc"], {self.hour: {self.host: 3}})

    def test_reject_identity_and_quota(self):
        self.write()
        with self.assertRaises(ValueError):
            n.identity("alp-operate", "../100", "1")
        self.store.quota = lambda: None
        with self.assertRaises(ValueError):
            n.persist(self.store, self.log, *self.args)
        self.assertFalse((self.root / "nexus").exists())

    def test_readback_failure(self):
        self.write()
        self.store.get = lambda _: b"bad"
        with self.assertRaises(ValueError):
            n.persist(self.store, self.log, *self.args)


if __name__ == "__main__":
    unittest.main()
