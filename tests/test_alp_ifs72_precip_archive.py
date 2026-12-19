"""Preserve original IFS72 precipitation fields, not derived increments."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_radiation_preserve as p


class PrecipArchive(unittest.TestCase):
    def test_exact_pin(self):
        pin = (50503205570, 18903670, "35d3ecb83a403bf0e31bf0ace549b56412e38c06e4b8a04c71bc0ef0c83d1162")
        self.assertEqual(p.ARTIFACTS[17316176022], pin)
        self.assertEqual(p.archive_path(17316176022, pin[0], pin[2]),
                         f"alp/runs/radiation/{pin[0]}/17316176022-{pin[2]}.zip")
