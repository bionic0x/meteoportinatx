"""Regression against the versioned archived OSM evidence, not ground truth."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from geo05_grandvalira_audit import audit, OSM  # noqa: E402


class GrandvaliraAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = json.loads(
            (ROOT / "docs/datos/innivacion/grandvalira-osm-audit-20261218.json")
            .read_text(encoding="utf-8")
        )
        cls.actual = audit(OSM)

    def test_exact_snapshot(self):
        for key, value in self.actual.items():
            self.assertEqual(value, self.expected[key], key)

    def test_missing_is_not_zero(self):
        self.assertIsNone(self.actual["sector_assignment"])
        self.assertIsNone(self.actual["lift_inventory"])
        self.assertIsNone(self.actual["hydraulic_connections"])
        self.assertFalse(self.actual["operational_use"])

    def test_no_operational_snowmaking_inference(self):
        g = self.actual["guns"]
        self.assertEqual(sum(g["association"].values()), g["candidates"])
        self.assertEqual(sum(g["altitude_bands_m"].values()), g["candidates"])
        self.assertEqual(g["types"], {"unknown": 573})
        self.assertEqual(self.actual["pistes"]["snowmaking_tags"], {"UNKNOWN": 514})
