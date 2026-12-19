"""Exact result pins for reproducible H10 experiments, not observed skill."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path

class StrictP4Archive(unittest.TestCase):
    def test_exact_pins(self):
        pins = {
            17319698668: (50513826949, 27635, "ca0cf6e5b20068d88d850829a525354b6f760e4c8d09517c7b225d80241faca6"),
        }
        for aid,pin in pins.items():
            with self.subTest(aid=aid):
                self.assertEqual(ARTIFACTS[aid],pin)
                self.assertEqual(archive_path(aid,pin[0],pin[2]),
                                 f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
