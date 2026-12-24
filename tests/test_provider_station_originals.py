import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_station_originals as p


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


class StationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)

    def test_aemet_headers_and_originals(self):
        def fetch(url, headers):
            if "/api/" in url:
                self.assertEqual(headers["api_key"], "secret")
                return p.encode({"estado": 200, "datos": p.AEMET + "/sh/data",
                                 "metadatos": p.AEMET + "/sh/meta"})
            self.assertEqual(headers, {})
            if url.endswith("/data"):
                return p.encode([{"indicativo": "B908X", "fecha": "2025-10-12", "prec": "70,2"}])
            return b'{"campos":[]}'
        result = p.aemet_capture(self.root, "secret", "B908X", "alice", fetch)
        self.assertEqual(result["rows"], 1)
        self.assertEqual(result["coverage"], "UNKNOWN")
        self.assertEqual(len(p.manifest(self.root)), 2)

    def test_reject_host(self):
        for url in ("http://opendata.aemet.es/opendata/sh/a", "https://evil.example/opendata/sh/a"):
            with self.assertRaises(ValueError):
                p.aemet_link(url)

    def test_no_keys(self):
        def fail(*args):
            self.fail("network called without credentials")
        report = p.run(self.root, {}, self.now, fail)
        self.assertTrue(all(x["state"] == "CREDENTIAL_NOT_CONFIGURED" for x in report["sources"].values()))
        self.assertFalse(report["operational"])

    def test_mf_preserves_original(self):
        station = {"id": "66000001"}
        def fetch(url, headers):
            self.assertEqual(headers["apikey"], "secret")
            return b"catalogue" if "liste-stations" in url else b'{"features":[]}'
        with patch.object(p.mf, "station_catalog", return_value=[station]), patch.object(
                p.mf, "measurement", return_value={"t": self.now.isoformat()}):
            result = p.mf_capture(self.root, "secret", self.now, fetch)
        self.assertEqual(result["recent_stations"], 1)
        self.assertEqual(len(p.manifest(self.root)), 2)

    def test_error_isolation(self):
        def fail(*args):
            raise OSError("private body")
        report = p.run(self.root, {"AEMET_API_KEY": "secret"}, self.now, fail)
        self.assertEqual(report["sources"]["aemet-B908X"], {"state": "UNKNOWN", "error_type": "OSError"})
        self.assertNotIn("private body", str(report))

    def test_archive_readback(self):
        (self.root / "example").write_bytes(b"original")
        report = {"originals": p.manifest(self.root)}
        store = Store()
        path = p.persist(store, self.root, report)
        self.assertEqual(store.get(path + "/receipt.json"), p.encode(report))
        (self.root / "example").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            p.persist(store, self.root, report)


if __name__ == "__main__":
    unittest.main()
