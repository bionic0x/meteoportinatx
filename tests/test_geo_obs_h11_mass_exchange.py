import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_h11_mass_exchange import self_test  # noqa: E402

class H11MassExchangeTests(unittest.TestCase):
    def test_mass_and_energy(self):
        self_test()
