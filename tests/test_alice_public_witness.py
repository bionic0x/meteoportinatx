"""Bounded public witness contracts, no network."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alice_public_witness as a


class Witness(unittest.TestCase):
    def test_exact_urls(self):
        self.assertTrue(a.approved(a.SOCIB+"fileServer/"+a.SAPO_FILE, "sapo"))
        self.assertFalse(a.approved(a.SOCIB+"fileServer/"+a.SAPO_FILE+"?x=1", "sapo"))
        self.assertFalse(a.approved("https://thredds.socib.es.evil.org/a", "sapo"))
        self.assertTrue(a.approved(a.radar_url("acrr"), "acrr"))

    def test_radar_end_label(self):
        root = "https://s3.r1.cloud.eumetsat.int/openradar-archive/2025/10/12/OPERA/COMP/"
        ok = root+"OPERA@20251012T0700@0@ACRR.h5"
        wrong = root+"OPERA@20251012T0600@0@ACRR.h5"
        raw = json.dumps({"data": [wrong, ok, ok, ok+"?signature=x",
                                  ok.replace("s3.r1.cloud.eumetsat.int","evil.org")]})
        self.assertEqual(a.radar_links(raw, "acrr"), [ok])
        self.assertFalse(a.radar_links(raw, "dbzh"))

    def test_nc_signature(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"a.nc"
            p.write_bytes(b"CDF\x01")
            self.assertTrue(a.nc_signature(p))
            p.write_bytes(b"<html>")
            self.assertFalse(a.nc_signature(p))

    def test_no_guess_wmop(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            calls = []
            def fake(url, target, path, cap):
                calls.append(url)
                path.write_bytes(b"<catalog/>")
                return {"name": path.name}
            report = {"attempts": 0, "files": []}
            a.capture("wmop", root, report, fake)
            self.assertEqual(report["state"], "EXACT_WMOP_DATASET_NOT_CONFIRMED")
            self.assertEqual(len(calls), 1)
