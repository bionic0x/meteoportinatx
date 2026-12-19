"""Pin the H10 stable exchange replay receipt."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path


class H10StableReceipt(unittest.TestCase):
    def test_exact_pin(self):
        aid = 17321363144
        pin = (50517182011, 25955, "c37fad8b2683e2f1a318903cfada4a6a10f2159fec59ea0b11d1b02b3c195ba7")
        self.assertEqual(ARTIFACTS[aid], pin)
        self.assertEqual(archive_path(aid, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
