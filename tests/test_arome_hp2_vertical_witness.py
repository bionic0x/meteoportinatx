import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_hp2_vertical_witness import diagnostic_height,G0


class Witness(unittest.TestCase):
    def test_nominal_reference(self):
        r=diagnostic_height(1050*G0,50,1000)
        self.assertAlmostEqual(r["nominal_delta_m"],0)
        self.assertGreater(r["spherical_delta_m"],0)

    def test_invalid_support(self):
        for z,h in ((float("nan"),50),(10000,-1),(1e9,50)):
            with self.assertRaises(ValueError):
                diagnostic_height(z,h,1000)


if __name__=="__main__":
    unittest.main()
