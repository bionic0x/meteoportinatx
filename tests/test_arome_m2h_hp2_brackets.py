import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_m2h_hp2_brackets import interpolate_witness

class Witness(unittest.TestCase):
    def test_strict_bracket(self):
        r=interpolate_witness(1050,1000,1100,270,280)
        self.assertEqual(r["state"],"EXPERIMENTAL_WITNESSED")
        self.assertAlmostEqual(r["temperature_c"],275-273.15)
    def test_reject_outside_missing_or_reversed(self):
        for args in ((999,1000,1100,270,280),(1050,None,1100,270,280),(1050,1100,1000,270,280),(1100,1000,1200,270,280)):
            self.assertEqual(interpolate_witness(*args)["state"],"UNKNOWN")
    def test_exact_level(self):
        self.assertEqual(interpolate_witness(1000,1000,1000,270,270)["state"],"EXPERIMENTAL_WITNESSED")
