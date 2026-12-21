"""The AEMET season acquisition may not consume credentials from a PR."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class AemetSeasonBoundary(unittest.TestCase):
    def test_acquisition_is_manual_main_only(self):
        src=(ROOT/".github/workflows/temporadas-aemet.yml").read_text()
        offline,live=src.split("\n  la-molina:\n",1)
        self.assertIn("if: github.event_name == 'pull_request'",offline)
        self.assertNotIn("secrets.",offline)
        self.assertIn("test_temporadas_nieve.py",offline)
        expected="    if: github.repository == 'bionic0x/meteoportinatx' && github.ref == 'refs/heads/main' && github.event_name == 'workflow_dispatch'"
        self.assertIn(expected,live.splitlines())
        self.assertIn("AEMET_API_KEY: ${{ secrets.AEMET_API_KEY }}",live)
        self.assertIn("contents: read",src)
