"""Exact immutable first H10 dry/wet private replay result."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_radiation_preserve as p


class PrivateResultArchive(unittest.TestCase):
    def test_exact_pin(self):
        pin = (50503396052, 24832, "051dd3cbaed6ef617f0cdcf6f6b580e97da0fcfe9add5ca81a88eaa4f407de02")
        self.assertEqual(p.ARTIFACTS[17316076137], pin)
        self.assertEqual(p.archive_path(17316076137, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/17316076137-{pin[2]}.zip")
