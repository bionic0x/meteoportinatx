import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_cold_psychrometry import es,psychro

class Phase(unittest.TestCase):
    def test_saturation(self):
        self.assertAlmostEqual(es(.01),611.14)
        self.assertLess(es(-10,True),es(-10))
    def test_phase_hypothesis(self):
        r=psychro(-5,80,80000)
        self.assertLess(r["rh_ice_adjusted_liquid"],r["operational"])
        self.assertLess(r["ice_bulb"],-5)
    def test_warm_and_missing(self):
        r=psychro(5,80,90000)
        self.assertIsNone(r["ice_bulb"])
        self.assertAlmostEqual(r["rh_ice_adjusted_liquid"],r["operational"],delta=.02)
        self.assertIsNone(psychro(-5,101,80000))
