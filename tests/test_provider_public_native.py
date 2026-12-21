import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_public_native as p


class Store:
    def __init__(self):
        self.data = {}

    def quota(self):
        return {"libre_bytes": 4_000_000_000}

    def put(self, path, raw):
        if path in self.data and self.data[path] != raw:
            raise ValueError("conflict")
        self.data[path] = raw

    def get(self, path):
        return self.data[path]


def xfetch(dataset, params):
    if dataset == "4fb2-n3yi":
        return b'[{"variable":"temperature"}]', "source"
    label = params["$where"].split("data_lectura >= '")[1].split("'")[0]
    rows = [{"codi_estacio": s, "codi_variable": "32", "data_lectura": label,
             "codi_estat": "V", "valor_lectura": 2.3} for s in p.alp_xema.STATIONS]
    return p.encode(rows), "source"


def nfetch(url):
    from urllib.parse import parse_qs, urlsplit
    q = parse_qs(urlsplit(url).query)
    if "collections" in url:
        cid = {"GPM_3IMERGHH": p.IMERG_COLLECTION,
               "GPM_3IMERGHHL": p.IMERG_LATE_COLLECTION}.get(q["short_name"][0], "C123-TEST")
        return p.encode({"hits": 1, "items": [{"meta": {"concept-id": cid},
             "umm": {"ShortName": q["short_name"][0], "Version": q["version"][0]}}]})
    cid = q["collection_concept_id"][0]
    if cid in p.IMERG_COLLECTIONS.values():
        assert "bounding_box" not in q
        start = datetime.fromisoformat(q["temporal"][0].split(",")[0].replace("Z", "+00:00"))
        items = []
        for i in range(48):
            a = start + timedelta(minutes=30*i)
            b = a + timedelta(seconds=1799)
            items.append({"meta": {"concept-id": f"G{i+1}-GES_DISC",
                                   "collection-concept-id": cid},
                          "umm": {"TemporalExtent": {"RangeDateTime": {
                              "BeginningDateTime": p.iso(a), "EndingDateTime": p.iso(b)}}}})
        return p.encode({"hits": len(items), "items": items})
    return p.encode({"hits": 1, "items": [{"meta": {"concept-id": "G123-TEST",
             "collection-concept-id": "C123-TEST"}}]})


class PublicTests(unittest.TestCase):
    def setUp(self):
        self.end = datetime(2025, 3, 2, tzinfo=timezone.utc)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_windows(self):
        w = list(p.windows(self.end))
        self.assertEqual(len(w), 8)
        self.assertEqual(w[-1][1], self.end)
        self.assertTrue(all(a[1] == b[0] for a, b in zip(w, w[1:])))
        with self.assertRaises(ValueError):
            list(p.windows(self.end, 49))

    def test_xema(self):
        r = p.xema_capture(self.root, self.end, fetch=xfetch)
        self.assertEqual(r["station_rows"], {"DP": 8, "Z3": 8, "Z9": 8})
        self.assertEqual(r["temporal_completeness"], "UNKNOWN")
        self.assertEqual(len(list(self.root.iterdir())), 9)

    def test_xema_truncation(self):
        def fetch(dataset, params):
            return p.encode([{}] * p.alp_xema.LIMIT), "source"
        with self.assertRaises(ValueError):
            p.xema_capture(self.root, self.end, fetch=fetch)

    def test_nasa(self):
        r = p.nasa_discover(self.root, "imerg_final", nfetch)
        self.assertEqual(len(r["granule_ids"]), 48)
        self.assertTrue(r["catalogue_daily_support_complete"])
        self.assertEqual(r["query_scope"], "GLOBAL_TEMPORAL_ONLY")
        self.assertFalse(r["native_coverage_verified"])

    def test_imerg_version_transition(self):
        final = p.nasa_discover(self.root, "imerg_final", nfetch)
        late = p.nasa_discover(self.root, "imerg_late", nfetch)
        self.assertEqual(final["reference_day"], "2025-09-29")
        self.assertEqual(final["run_class"], "FINAL")
        self.assertEqual(late["reference_day"], "2025-10-12")
        self.assertEqual(late["run_class"], "LATE")
        self.assertEqual(late["scientific_role"], "ALICE_CANDIDATE_NOT_FINAL")
        self.assertTrue(late["catalogue_daily_support_complete"])
        self.assertFalse(late["native_coverage_verified"])

    def test_imerg_missing_slots(self):
        def fetch(url):
            if "collections" in url:
                return nfetch(url)
            import json
            data = json.loads(nfetch(url))
            data["items"].pop()
            data["hits"] -= 1
            return p.encode(data)
        result = p.nasa_discover(self.root, "imerg_final", fetch)
        self.assertEqual(result["state"], "IMERG_CATALOGUE_INCOMPLETE")
        self.assertEqual(result["catalogue_slots"], 47)
        self.assertEqual(result["missing_slots_utc"], ["2025-09-29T23:30:00Z"])

    def test_ambiguous_collection(self):
        def fetch(url):
            return b'{"hits":0,"items":[]}'
        self.assertEqual(p.nasa_discover(self.root, "smap_l4", fetch)["state"], "COLLECTION_UNRESOLVED")

    def test_persistence(self):
        r = p.run(self.root, self.end, hours=6, xfetch=xfetch, nfetch=nfetch)
        self.assertFalse(r["operational"])
        self.assertEqual(len(r["originals"]), 12)
        store = Store()
        path = p.persist(store, self.root, r)
        self.assertEqual(store.get(path + "/receipt.json"), p.encode(r))
        self.assertEqual(p.persist(store, self.root, r), path)
        (self.root / "xema-00.json").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            p.persist(store, self.root, r)

    def test_isolation(self):
        def fail(*args):
            raise OSError("network")
        r = p.run(self.root, self.end, hours=6, xfetch=fail, nfetch=nfetch)
        self.assertEqual(r["sources"]["xema"]["state"], "UNKNOWN")
        self.assertEqual(r["sources"]["viirs_snow"]["state"], "CATALOGUE_CANDIDATES_ONLY")


if __name__ == "__main__":
    unittest.main()
