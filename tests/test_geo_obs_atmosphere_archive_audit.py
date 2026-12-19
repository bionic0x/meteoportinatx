"""Frozen atmospheric first-capture integrity tests."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_atmosphere_archive_audit import self_test  # noqa: E402

class FrozenCloudArchiveTests(unittest.TestCase):
    def test_contract(self):
        self_test()
