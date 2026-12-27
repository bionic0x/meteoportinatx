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

    def test_evap_keeps_exact_temporal_partition(self):
        old = list(cds.plan("alice"))
        new = list(cds.plan("alice-evap"))
        self.assertEqual(len(new), 9)
        self.assertEqual(sum(map(cds.count, new)), 12480)
        frozen = {
            "a7b77ae2d4afc330d03fb39a51d3ba2ce3961e13f4dbfaa133ff36d905ae03fb",
            "71a2fc8c88a905a567a09961938abc1202f85165c7ab700c184f54a929535cc2",
            "fcc1c8185ef3b7cb5cf324ea1214a717a17c386cc3f07e8fa07fbe01d60db5d3",
            "d61a19e9c23a38d49083283143c91fb37e164ebe0a96f1d9737e21f5bac594c8",
            "c41e60770a0d87d6e62ca1a681a98478f729e87dfbc20f0f25e230745e5b4729",
            "8fc1a420a559dfd477b9e89ecc598fd1540cda701d22e6107f3298086ea098e6",
            "796e1beea6d98bdd788dbcaa5b1e9099b335eb6e00b871f889f41617909ec0a5",
            "ae799f1dd8caba36811e75ad84fa5f4028f4843f4ed698e166f5488c7a9c96bd",
            "5c22b7281c562c7f467bd751510b699ac2725169731f6fe6b9582402ee7deaa0",
        }
        self.assertEqual({cds.request_id(r) for r in old}, frozen)
        self.assertEqual(len({cds.request_id(r) for r in new}), 9)
        self.assertFalse(frozen & {cds.request_id(r) for r in new})
        for a, b in zip(old, new):
            self.assertEqual({k:v for k,v in a.items() if k != "variable"},
                             {k:v for k,v in b.items() if k != "variable"})
            self.assertEqual(tuple(b["variable"]), cds.EVAPORATION_COMPONENTS)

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
