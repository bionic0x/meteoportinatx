import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_m2h import interpolate


class HeightInterpolation(unittest.TestCase):
    def test_signed_inversion(self):
        r=interpolate({20:270,35:273},1025,1000)
        self.assertEqual(r["state"],"EXPERIMENTAL_CONDITIONAL")
        self.assertAlmostEqual(r["temperature_c"],271-273.15)
        self.assertGreater(r["gradient_c_km"],0)

    def test_no_extrapolation_or_bridge(self):
        self.assertEqual(interpolate({20:270,50:280},1030,1000)["state"],"UNKNOWN")
        self.assertEqual(interpolate({10:270},1005,1000)["state"],"UNKNOWN")
        self.assertEqual(interpolate({500:270},1501,1000)["state"],"UNKNOWN")

    def test_exact_level(self):
        self.assertEqual(interpolate({100:270},1100,1000)["levels_m"],[100,100])


if __name__=="__main__":
    unittest.main()
