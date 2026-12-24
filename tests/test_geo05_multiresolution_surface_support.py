import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_multiresolution_surface_support import band,classify

class SurfaceSupport(unittest.TestCase):
    def test_exact_boundaries(self):
        self.assertEqual([band(x) for x in (-1,0,2,10,625,626)],["BELOW_MODEL_TERRAIN","0_TO_2","2_TO_10","10_TO_625","10_TO_625","ABOVE_625"])
        self.assertTrue(classify(20,10))
        self.assertFalse(classify(19.99,10))
        self.assertTrue(classify(615,10))
        self.assertFalse(classify(615.01,10))

    def test_invalid_inputs(self):
        for h,x in ((float("nan"),0),(1,-1),(10,float("inf"))):
            with self.assertRaises(ValueError):classify(h,x)
