"""Packing, radiative closure and restore recurrence policies."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_atmospheric_packing_audit import self_test as packing_test  # noqa: E402
from geo_obs_orographic_radiative_budget import self_test as radiation_test  # noqa: E402
from geo_obs_recurring_restore import self_test as restore_test  # noqa: E402

class RadiativeRestoreTests(unittest.TestCase):
    def test_packing_witness(self):
        packing_test()

    def test_radiative_budget(self):
        radiation_test()

    def test_restore_history(self):
        restore_test()
