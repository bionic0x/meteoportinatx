"""Offline contract checks for the pinned RC4 pilot replay."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4
from alp_rc4_pilot_replay import ARTIFACT_SHA, PUBLISHED, report, restore_forecast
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

    def test_extended_window_queries_from_the_frozen_day(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/alp-rc4-pilot-replay.yml").read_text()
        self.assertIn("cron: '13 13 20-31 12 *'", workflow)
        self.assertIn("cron: '13 13 1-10 1 *'", workflow)
        self.assertIn("retention-days: 90", workflow)
        self.assertIn("now < datetime(2027,1,11,tzinfo=timezone.utc)", workflow)
        self.assertIn("observations --out xema --since 2026-12-18T00:00:00Z", workflow)
        self.assertLess(alp_rc4.utc("2026-12-18T00:00:00Z"), PUBLISHED)

    def queried(self, *extra):
        now = alp_rc4.utc("2027-01-10T13:13:00Z")
        meta = json.dumps([{"codi_variable": c, "nom_variable": n, "unitat": u}
                           for c, (n, u) in alp_rc4.CODES.items()]).encode()
        with tempfile.TemporaryDirectory() as tmp, patch.object(alp_rc4, "clock", return_value=now), \
             patch.object(alp_rc4, "fetch", side_effect=lambda name, _: (meta if name == "4fb2-n3yi" else b"[]", "")) as fetch, \
             patch.object(sys, "argv", ["alp_rc4", "observations", "--out", str(Path(tmp) / "x"), *extra]), \
             patch("builtins.print"):
            self.assertEqual(alp_rc4.main(), 0)
        return [c.args[1]["$where"] for c in fetch.call_args_list if c.args[0] == "nzvn-apee"]

    def test_observation_start(self):
        fixed = self.queried("--since", "2026-12-18T00:00:00Z")
        self.assertEqual(len(fixed), len(alp_rc4.STATIONS))
        self.assertTrue(all(w.endswith("data_lectura >= '2026-12-18T00:00:00'") for w in fixed))
        self.assertTrue(all(w.endswith("data_lectura >= '2027-01-03T13:13:00'") for w in self.queried()))
        with self.assertRaisesRegex(ValueError, "future"):
            self.queried("--since", "2027-02-01T00:00:00Z")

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
