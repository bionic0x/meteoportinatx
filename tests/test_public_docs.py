"""Offline portal and recorded-receipt regressions."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_docs  # noqa: E402
import public_docs  # noqa: E402


class PublicDocsTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "docs/SCIENCE-CATALOG.json").read_text(encoding="utf-8"))
        self.status = json.loads((ROOT / "RELEASE_STATUS.json").read_text(encoding="utf-8"))

    def test_receipt_malformed_support_and_digest_rejected(self):
        bad = copy.deepcopy(self.data)
        bad["receipts"][1]["products"][1]["snow"] = 1
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        bad["receipts"][0]["artifact"]["drive_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        bad["receipts"][0]["artifact"]["restore"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        del bad["receipts"][0]["artifact"]["restore"]
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        bad["receipts"][2]["support"]["calibrated"] = True
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        bad["receipts"][2]["support"]["hours"] = 241
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)
        bad = copy.deepcopy(self.data)
        bad["receipts"][2]["artifact"]["members"].pop()
        with self.assertRaises(ValueError):
            generate_docs.validate(bad)

    def test_scheduled_receipts_fail_closed(self):
        for rid, key, value in (
                ("a1_restore_20261221_0046", "source", "github"),
                ("a1_restore_20261221_0046", "campaign_receipt", True),
                ("a1_restore_20261221_0625", "pending", 1),
                ("sat_cycle_20261221_0227", "continuous_coverage_verified", True),
                ("sat_cycle_20261221_0227", "checkpoint_sha256", "invalid")):
            with self.subTest(receipt=rid, key=key):
                bad = copy.deepcopy(self.data)
                next(r for r in bad["receipts"] if r["id"] == rid)["support"][key] = value
                with self.assertRaises(ValueError):
                    generate_docs.validate(bad)

    def test_zero_valid_pixels_are_unknown(self):
        self.assertEqual(generate_docs.receipt_fraction(self.data["receipts"][1]["products"][1]),
                         "UNKNOWN")
        self.assertEqual(generate_docs.receipt_fraction(self.data["receipts"][1]["products"][0]),
                         "64.47%")

    def test_escaped_public_metadata_and_language_navigation(self):
        bad = copy.deepcopy(self.data)
        bad["tracks"][0]["scope"]["es"] = "<script>alert(1)</script>"
        es = public_docs.render_portal(bad, self.status, "es", "a" * 40)
        en = public_docs.render_portal(self.data, self.status, "en", "a" * 40)
        self.assertIn("&lt;script&gt;", es)
        self.assertNotIn("<script>", es)
        self.assertIn('href="en/"', es)
        self.assertIn('href="../"', en)
        self.assertIn('lang="en"', en)
        self.assertIn("NO GO", es)
        self.assertIn("UNKNOWN", en)
        self.assertNotIn("drive.google.com", es)
        with self.assertRaises(ValueError):
            public_docs.render_portal(self.data, self.status, "en", "../bad")

    def test_stage_only_curated_pages_and_hub_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text("<nav></nav>", encoding="utf-8")
            public_docs.stage_portal(ROOT, site)
            self.assertTrue((site / "docs/index.html").is_file())
            self.assertTrue((site / "docs/en/index.html").is_file())
            self.assertIn('href="docs/"', (site / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()),
                             ["docs/en/index.html", "docs/index.html", "index.html"])


if __name__ == "__main__":
    unittest.main()
