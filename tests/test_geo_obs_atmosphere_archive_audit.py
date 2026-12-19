"""Frozen atmospheric first-capture integrity tests."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_atmosphere_archive_audit import self_test, utc  # noqa: E402

class FrozenCloudArchiveTests(unittest.TestCase):
    def test_contract(self):
        self_test()

    def test_utc_z_and_offset(self):
        self.assertEqual(utc("2026-12-19T18:09:19Z"),utc("2026-12-19T18:09:19+00:00"))
        with self.assertRaises(ValueError):
            utc("2026-12-19T18:09:19+01:00")
