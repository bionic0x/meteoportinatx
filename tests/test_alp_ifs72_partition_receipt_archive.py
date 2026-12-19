"""Immutable first trusted-main precipitation reconciliation receipt."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path


class PartitionReceiptArchive(unittest.TestCase):
    def test_exact_pin(self):
        aid = 17316129519
        pin = (50505760789, 1988, "67bc6a89182a758feafc1566145b34dd205daa0c524f5fc2b96e803515efab9a")
        self.assertEqual(ARTIFACTS[aid], pin)
        self.assertEqual(archive_path(aid, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
