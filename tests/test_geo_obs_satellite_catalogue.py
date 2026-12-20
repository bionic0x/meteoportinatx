import json
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_satellite_catalogue as c


def nasa(hits=1, version="003"):
    return {"hits": hits, "items": [{"meta": {"concept-id": "G123-TEST", "revision-id": 1, "collection-concept-id": c.ATL24_COLLECTION},
        "umm": {"CollectionReference": {"EntryTitle": c.ATL24_TITLE},
                "DataGranule": {"Identifiers": [{"IdentifierType": "ProducerGranuleId",
                    "Identifier": f"ATL24_20200124051216_04350606_007_01_{version}_01.h5"}]},
                "GranuleUR": f"ATL24_20200124051216_04350606_007_01_{version}_01.h5_test", "TemporalExtent": {}}}]}


class CatalogueTests(unittest.TestCase):
    def test_native_domain_and_version(self):
        q = parse_qs(urlparse(c.plan("nasa")).query)
        self.assertEqual(q["bounding_box"], ["1.42,39.06,1.64,39.22"])
        self.assertEqual(q["version"], ["003"])

    def test_partial_not_coverage(self):
        x = c.inspect(json.dumps(nasa(101)).encode(), "nasa")
        self.assertEqual(x["state"], "PARTIAL_CATALOGUE_CANDIDATES")
        self.assertFalse(x["native_coverage_verified"])

    def test_version_gate(self):
        with self.assertRaises(ValueError):
            c.inspect(json.dumps(nasa(version="002")).encode(), "nasa")

    def test_empty_vs_inconsistent(self):
        x = c.inspect(b'{"hits":0,"items":[]}', "nasa")
        self.assertEqual(x["state"], "NO_CATALOGUE_MATCHES")
        with self.assertRaises(ValueError):
            c.inspect(b'{"hits":1,"items":[]}', "nasa")

    def test_eum_version2_bounded(self):
        url = c.plan("eumetsat", "0691", "2026-12-20T12:00:00Z", "2026-12-20T13:00:00Z")
        self.assertIn("/2.0.0/os?", url)
        self.assertEqual(parse_qs(urlparse(url).query)["pi"], ["EO:EUM:DAT:0691"])
        with self.assertRaises(ValueError):
            c.plan("eumetsat", "0691", "2026-12-20T00:00:00Z", "2026-12-21T00:00:00Z")

    def test_eum_candidates(self):
        start, end = "2026-12-20T12:00:00Z", "2026-12-20T13:00:00Z"
        data = {"type":"FeatureCollection","totalResults":2,"startIndex":0,
                "queries":{"request":[{"eo:parentIdentifier":"EO:EUM:DAT:0691",
                                      "time:start":start,"time:end":end}]},
                "features":[{"type":"Feature","id":"SYNTHETIC","properties":{
                    "identifier":"SYNTHETIC","parentIdentifier":"EO:EUM:DAT:0691",
                    "date":"2026-12-20T11:50:03Z/2026-12-20T12:00:03Z",
                    "updated":"2026-12-20T12:00:46.694Z"}}]}
        result = c.inspect(json.dumps(data).encode(), "eumetsat", "0691", start, end)
        self.assertEqual(result["state"], "PARTIAL_CATALOGUE_CANDIDATES")
        self.assertAlmostEqual(result["candidates"][0]["publication_lag_seconds"], 43.694)
        with self.assertRaises(ValueError):
            c.inspect(json.dumps(data).encode(), "eumetsat", "0662", start, end)
        data["features"][0]["properties"]["date"] = "2026-12-20T10:00:00Z/2026-12-20T10:10:00Z"
        with self.assertRaises(ValueError):
            c.inspect(json.dumps(data).encode(), "eumetsat", "0691", start, end)

    def test_receipt_failure_and_raw_preservation(self):
        with tempfile.TemporaryDirectory() as d:
            raw = b'{"unexpected":"schema"}'
            out = Path(d) / "probe"
            report = c.run(out, "nasa", fetch=lambda _:raw)
            self.assertEqual(report["state"], "UNKNOWN")
            self.assertEqual((out / "catalogue-original.json").read_bytes(), raw)
            self.assertEqual(report["raw_sha256"], c.sha(raw))
            self.assertFalse(report["ledger_eligible"])
            canonical = dict(report)
            digest = canonical.pop("receipt_sha256")
            self.assertEqual(digest, c.sha(json.dumps(canonical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()))

    def test_duplicate_and_nonfinite(self):
        for raw in (b'{"hits":0,"hits":1,"items":[]}', b'{"hits":NaN,"items":[]}'):
            with self.assertRaises(ValueError):
                c.inspect(raw, "nasa")


if __name__ == "__main__":
    unittest.main()
