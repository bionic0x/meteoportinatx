"""Slope area coupling, profile observation and radiation provenance contracts."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_slope_coupling import self_test as coupling_test  # noqa: E402
from geo_obs_profile_init import self_test as profile_test  # noqa: E402
from geo_obs_radiation_components import self_test as components_test  # noqa: E402

class SlopeCouplingTests(unittest.TestCase):
    def test_slope_mass_energy(self):
        coupling_test()

    def test_profile(self):
        profile_test()

    def test_components(self):
        components_test()
