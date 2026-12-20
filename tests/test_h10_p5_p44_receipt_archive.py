"""Exact immutable replay receipt identities, not calibration."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path


class H10P5P44ReceiptArchive(unittest.TestCase):
    def test_exact_pins(self):
        pins = {
            17321363144: (50517182011, 25955, "c37fad8b2683e2f1a318903cfada4a6a10f2159fec59ea0b11d1b02b3c195ba7"),
            17321746868: (50517952067, 133946, "e1cde24d765963b9cbc04011301a52f6f656afe4c014e5ff797ecb4964ed6d15"),
        }
        for aid,pin in pins.items():
            with self.subTest(artifact=aid):
                self.assertEqual(ARTIFACTS[aid],pin)
                self.assertEqual(archive_path(aid,pin[0],pin[2]),
                                 f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
