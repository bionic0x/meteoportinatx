"""Verify immutable stratified forcing receipt identity, not forecast skill."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path

class StratifiedForcingArchive(unittest.TestCase):
    def test_exact_pin(self):
        aid=17322475671
        pin=(50518615071,114307,"ca74f9a1602874c46d0d4c6b46d38906ed453e930319db7b268b39107595466e")
        self.assertEqual(ARTIFACTS[aid],pin)
        self.assertEqual(archive_path(aid,pin[0],pin[2]),f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
