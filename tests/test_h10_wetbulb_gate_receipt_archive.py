"""Exact wet-bulb gate result identity; no observed production claim."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path

class WetBulbGateReceiptArchive(unittest.TestCase):
    def test_exact_pin(self):
        aid = 17319057531
        pin = (50511290384, 23312, "dc396dd4b2482ff8eba7a77368d3ef6059dc1b67b030836ffb1d7b4c2fc5aace")
        self.assertEqual(ARTIFACTS[aid], pin)
        self.assertEqual(archive_path(aid, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
