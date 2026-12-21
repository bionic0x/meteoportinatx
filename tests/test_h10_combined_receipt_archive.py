"""Pin the exact first combined H10 natural and produced snow result."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path


class H10CombinedReceipt(unittest.TestCase):
    def test_exact_pin(self):
        aid = 17321092601
        pin = (50516737275, 12110, "a9f4796af0938b64d9bf1b11054baed258a2d62aab4af731f5beb06df3193978")
        self.assertEqual(ARTIFACTS[aid], pin)
        self.assertEqual(archive_path(aid, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
