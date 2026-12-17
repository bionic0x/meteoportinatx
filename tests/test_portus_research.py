"""Offline checks for the isolated PORTUS research adapter."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "portus_research", Path(__file__).resolve().parents[1] / "scripts" / "portus_research.py"
)
pr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pr)


class PortusResearchTests(unittest.TestCase):
    def test_discovery_only(self):
        html = b'<a href="2026/catalog.html">year</a><a href="https://evil.test/catalog.html">bad</a>'
        result = pr.discover("ibiza_tide", fetch=lambda url, limit: html)
        self.assertEqual(result["status"], "CATALOG_METADATA_ONLY")
        self.assertEqual(len(result["catalogs"]), 1)
        self.assertIsNone(result["data_time"])

    def test_empty_is_unknown(self):
        self.assertEqual(pr.discover("ibiza_tide", fetch=lambda *_: b"error")["status"], "UNKNOWN")

    def test_reject_wrong_host_and_traversal(self):
        for url in (
            "https://evil.test/thredds/catalog/tidegauge_ibi2/catalog.html",
            pr.BASE + "catalog/tidegauge_ibi2/../other/catalog.html",
            pr.BASE + "catalog/tidegauge_ibi2/%2e%2e/catalog.html",
        ):
            with self.assertRaises(ValueError):
                pr.checked_url(url, "ibiza_tide", "catalog")

    def test_permission_required_before_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            grant = Path(tmp) / "grant.json"
            grant.write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                pr.acquire("ibiza_tide", pr.BASE + "fileServer/tidegauge_ibi2/test.nc",
                           grant, tmp, fetch=lambda *_: self.fail("unexpected fetch"))

    def test_no_private_acquisition_in_ci(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaises(ValueError):
                pr.private_root("/tmp/not-created-by-test")

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data"
            pr.write_once(path, b"one")
            pr.write_once(path, b"one")
            with self.assertRaises(ValueError):
                pr.write_once(path, b"two")
            self.assertEqual(path.read_bytes(), b"one")

    def test_metadata_walk_descriptors_only(self):
        base = pr.BASE + "catalog/tidegauge_ibi2/"
        dataset = "tidegauge_ibi2/latest/sample.nc"
        dods = pr.BASE + "dodsC/" + dataset
        seen = []
        def fetch(url, limit):
            seen.append(url)
            self.assertEqual(limit, pr.MAX_CATALOG)
            if url == base + "catalog.html":
                return b'<a href="latest/catalog.html">latest</a>'
            if url == base + "latest/catalog.html":
                return ('<a href="catalog.html?dataset=' + dataset + '">sample</a>').encode()
            if "?" in url:
                return ('<a href="' + dods + '.html">OPeNDAP</a>').encode()
            if url == dods + ".dds":
                return b"Dataset {\n Float64 time[time = 10];\n Float32 sea_level[time = 10];\n} sample;"
            if url == dods + ".das":
                return b'Attributes {\n time { String units "seconds since 1970-01-01"; }\n}'
            self.fail("unexpected data request")
        result = pr.inspect("ibiza_tide", fetch=fetch)
        self.assertEqual(result["status"], "DESCRIPTORS_VERIFIED")
        self.assertEqual(result["variables"], ["sea_level", "time"])
        self.assertIsNone(result["data_time"])
        self.assertEqual(len(seen), 5)

    def test_unadvertised_service_not_requested(self):
        base = pr.BASE + "catalog/tidegauge_ibi2/catalog.html"
        calls = []
        def fetch(url, limit):
            calls.append(url)
            if url == base:
                return b'<a href="?dataset=tidegauge_ibi2/sample.nc">sample</a>'
            if url.startswith(base + "?"):
                return b'<a href="https://evil.test/sample.nc.html">untrusted</a>'
            self.fail("service not advertised")
        result = pr.inspect("ibiza_tide", fetch=fetch)
        self.assertEqual(result["status"], "DATASET_METADATA_ONLY")
        self.assertFalse(result["opendap_advertised"])
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
