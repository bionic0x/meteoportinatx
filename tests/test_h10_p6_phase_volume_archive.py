"""Exact geometry receipt, not observed depth."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path

class PhaseVolumeArchive(unittest.TestCase):
    def test_exact_pin(self):
        aid=17322437268
        pin=(50519132937,285952,"78086ce1b5defd3f14154c80c2c1039e2a8217b1aa59374ae20395bda562bc27")
        self.assertEqual(ARTIFACTS[aid],pin)
        self.assertEqual(archive_path(aid,pin[0],pin[2]),f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
