"""Offline contracts for CDS acquisition; never use credentials."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import copernicus_native as cds
import provider_native_inventory as inventory


def fake_grib(n):
    return (b"GRIB" + bytes([0, 0, 12, 1]) + b"7777") * n


class Store:
    def __init__(self):
        self.data = {}

    def stat(self, path):
        if path not in self.data:
            return None
        raw = self.data[path]
        return {"sha256": cds.digest(raw), "size": len(raw)}

    def get(self, path):
        return self.data[path]

    def put(self, path, raw):
        if path in self.data and self.data[path] != raw:
            raise ValueError("conflict")
        self.data[path] = raw

    def quota(self):
        return {"libre_bytes": 4_000_000_000}


def jobs(*items):
    return SimpleNamespace(json={"jobs": list(items)})


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.req = next(cds.plan("alice"))

    def test_registry_never_claims_live(self):
        report = inventory.inventory(Path(__file__).resolve().parents[1])
        self.assertEqual(len(report), 9)
        self.assertTrue(all(not p['operational'] and p['live_status'] == 'UNKNOWN' for p in report.values()))
        self.assertTrue(all(report['cds']['entrypoints'].values()))

    def test_exact_alice_plan(self):
        p = list(cds.plan("alice"))
        self.assertEqual(len(p), 9)
        self.assertEqual(sum(map(cds.count, p)), 71760)
        self.assertTrue(all(cds.count(r) <= cds.LIMIT for r in p))
        self.assertEqual(len({cds.request_id(r) for r in p}), 9)
        self.assertEqual(self.req["area"], [39.5, 1.0, 38.7, 2.0])

    def test_alp_snow_profile(self):
        r = next(cds.plan("alp-pilot"))
        self.assertIn("snowfall", r["variable"])
        self.assertIn("snow_depth_water_equivalent", r["variable"])
        self.assertEqual(len(r["time"]), 24)

    def test_scalar_and_list(self):
        alternate = dict(self.req, year=["2025"], variable=list(reversed(self.req["variable"])))
        self.assertEqual(cds.request_id(alternate), cds.request_id(self.req))
        self.assertNotEqual(cds.request_id(dict(self.req, area=[39.2, 1.1, 38.5, 1.7])),
                            cds.request_id(self.req))

    def test_grib_errors(self):
        self.assertEqual(cds.grib_count(fake_grib(3)), 3)
        for raw in (b"", b"<html>", fake_grib(1)[:-1], fake_grib(1) + b"x"):
            with self.assertRaises(ValueError):
                cds.grib_count(raw)

    def test_preserve_and_restore(self):
        store = Store()
        raw = fake_grib(cds.count(self.req))
        obj = cds.preserve(store, self.req, raw, "job")
        self.assertEqual(cds.restore(store, self.req), obj)
        self.assertFalse(obj["operational"])
        self.assertEqual(cds.preserve(store, self.req, raw, "other"), obj)
        # Same message count, different bytes: a valid longer first GRIB1 message.
        different = b"GRIB" + bytes([0, 0, 16, 1]) + b"ABCD7777" + raw[12:]
        with self.assertRaises(ValueError):
            cds.preserve(store, self.req, different, "other")
        original, _ = cds.paths(self.req)
        store.data[original] = fake_grib(2)
        with self.assertRaises(ValueError):
            cds.restore(store, self.req)

    def test_orphan_stops(self):
        store = Store()
        store.data[cds.paths(self.req)[0]] = fake_grib(cds.count(self.req))
        with self.assertRaises(ValueError):
            cds.restore(store, self.req)

    def test_active_exact_reuse(self):
        client = Mock()
        client.get_jobs.return_value = jobs({"processID": cds.DATASET, "jobID": "active"})
        client.get_remote.return_value = SimpleNamespace(request=self.req)
        remote, status = cds.select_remote(client, self.req, True)
        self.assertEqual(status, "EXISTING_ACTIVE")
        self.assertEqual(remote.request, self.req)
        client.submit.assert_not_called()

    def test_other_active_blocks(self):
        client = Mock()
        client.get_jobs.return_value = jobs({"processID": "other", "jobID": "other"})
        self.assertEqual(cds.select_remote(client, self.req, True), (None, "QUEUE_BUSY"))
        client.submit.assert_not_called()

    def test_successful_reuse(self):
        client = Mock()
        client.get_jobs.side_effect = [jobs(), jobs({"processID": cds.DATASET, "jobID": "done"})]
        client.get_remote.return_value = SimpleNamespace(request=self.req)
        self.assertEqual(cds.select_remote(client, self.req, False)[1], "EXISTING_SUCCESSFUL")
        client.submit.assert_not_called()

    def test_adopt_never_submits(self):
        client = Mock()
        client.get_jobs.return_value = jobs()
        self.assertEqual(cds.select_remote(client, self.req, False), (None, "NO_EXISTING_JOB"))
        client.submit.assert_not_called()

    def test_submit_once(self):
        client = Mock()
        client.get_jobs.return_value = jobs()
        self.assertEqual(cds.select_remote(client, self.req, True)[1], "SUBMITTED")
        client.submit.assert_called_once_with(cds.DATASET, self.req)


if __name__ == "__main__":
    unittest.main()
