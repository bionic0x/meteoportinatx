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

    def test_multiagent_consolidation_deduplicates_and_marks_unknown(self):
        self.write(3)
        n.persist(self.store, self.log, *self.args)
        self.write(4)
        other = ("nwp-capture", "101", "1")
        n.persist(self.store, self.log, *other, self.commit)
        result = n.consolidate(self.store, [self.args[:3], self.args[:3], other, ("nwp-capture", "102", "1")])
        self.assertEqual(result["observed_attempts"], 7)
        self.assertEqual(result["requested_receipts"], 3)
        self.assertEqual(result["agents"]["nwp-capture"]["missing_or_invalid"], 1)
        self.assertFalse(result["global_budget_verified"])

    def test_nwp_projection_retains_weather_counts_without_other_hosts(self):
        row = {"hosts": {self.host: 2, "oauth2.googleapis.com": 3},
               "hours_utc": {self.hour: {self.host: 2, "oauth2.googleapis.com": 3}}}
        self.log.write_text(json.dumps(row) + "\n")
        r = n.receipt(self.log, "nwp-capture", "101", "1", self.commit)
        self.assertEqual(r["hours_utc"], {self.hour: {self.host: 2}})
        self.assertEqual(r["state"], "MEASURED")
        self.assertNotIn("oauth2", json.dumps(r))

    def test_consolidation_absence_and_bad_schema(self):
        self.assertIsNone(n.consolidate(self.store, [self.args[:3]])["observed_attempts"])
        self.write()
        n.persist(self.store, self.log, *self.args)
        path = self.root / n.identity(*self.args[:3])
        obj = json.loads(path.read_bytes())
        obj["hours_utc"]["2026-12-18T13"] = {"private.example": 20}
        path.write_text(json.dumps(obj))
        result = n.consolidate(self.store, [self.args[:3]])
        self.assertIsNone(result["observed_attempts"])
        self.assertEqual(result["agents"]["alp-operate"]["missing_or_invalid"], 1)

    def test_readback_failure(self):
        self.write()
        self.store.get = lambda _: b"bad"
        with self.assertRaises(ValueError):
            n.persist(self.store, self.log, *self.args)


if __name__ == "__main__":
    unittest.main()
