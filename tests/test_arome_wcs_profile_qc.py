import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_profile_qc import wet_bulb_warm,compare_errors

class Contract(unittest.TestCase):
    def test_saturated(self):
        self.assertAlmostEqual(wet_bulb_warm(10,100,90000),10)
    def test_warm_root(self):
        self.assertAlmostEqual(wet_bulb_warm(4.385766601562523,76.19153213500977,88085.9140625),2.638569385,places=7)
    def test_invalid_or_frozen(self):
        self.assertIsNone(wet_bulb_warm(-2,90,90000))
        self.assertIsNone(wet_bulb_warm(1,10,90000))
        self.assertIsNone(wet_bulb_warm(10,101,90000))
        self.assertEqual(compare_errors([]),{"n":0})
