"""Pin the exact matched pilot directional shadow receipt."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path


class PilotShadowArchive(unittest.TestCase):
    def test_exact_pin(self):
        aid=17322497730
        pin=(50520392324,147167,"7b298e5f2be7746562f505ba9ca2e5e056f0225499255200f289d0c43d92d0fb")
        self.assertEqual(ARTIFACTS[aid],pin)
        self.assertEqual(archive_path(aid,pin[0],pin[2]),
                         f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
