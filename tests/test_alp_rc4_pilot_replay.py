"""Offline contract checks for the pinned RC4 pilot replay."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_rc4_pilot_replay import ARTIFACT_SHA, report, restore_forecast
from alp_rc4 import digest


class PilotReplayTests(unittest.TestCase):
    def test_permanent_archive_contract(self):
        root = Path(__file__).resolve().parents[1]
        doc = json.loads((root / "docs/datos/alp-rc4-pilot-manifest.json").read_text())
        self.assertEqual(doc["artifacts"][0]["sha256"], ARTIFACT_SHA)
        self.assertEqual(doc["artifacts"][0]["artifact_id"], 17215728729)
        self.assertEqual(doc["release_tag"], "archivo-alp-rc4-pilot-2026-12-18")
        workflow = (root / ".github/workflows/alp-rc4-pilot-replay.yml").read_text()
        self.assertIn("s.fetch(doc,", workflow)
        self.assertNotIn("actions/artifacts/", workflow)
        archive = (root / ".github/workflows/archive-alp-rc4-pilot.yml").read_text()
        self.assertNotIn("pull_request:", archive)
        self.assertIn("s.restore(doc,", archive)
        self.assertIn("branches: [main]", archive)

    def test_hash_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "pilot.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("forecast/receipt.json", "{}")
                z.writestr("xema/measurements.json", "[]")
            out = root / "out"
            out.mkdir()
            with self.assertRaises(ValueError):
                restore_forecast(archive, out, "bad")
            restore_forecast(archive, out, digest(archive.read_bytes()))
            self.assertEqual(list(out.iterdir()), [out / "receipt.json"])

    def test_invalid_archive_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "pilot.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("forecast/../receipt.json", "{}")
            with self.assertRaises(ValueError):
                restore_forecast(archive, root, digest(archive.read_bytes()))

    def test_pressure_not_promoted(self):
        row = {"variable": "wet_bulb_c"}
        r = report({"pairs": [row]})
        self.assertEqual(r["pairs"], [])
        self.assertEqual(r["withheld_wet_bulb_candidate_pairs"], 1)
        self.assertFalse(r["skill_verified"])
        self.assertEqual(r["pressure_reference_status"], "UNVERIFIED")
