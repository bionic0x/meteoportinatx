import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_rc4_station_exact_grid as e


class ExactGridTests(unittest.TestCase):
    def test_explicit_bilinear_plane(self):
        z=[[0.,10.],[20.,30.]]
        self.assertAlmostEqual(e.interpolate_cell(z,.25,.5),10.)
        self.assertTrue(math.isnan(e.interpolate_cell(z,-.1,.5)))
        z[1][1]=float("nan")
        self.assertTrue(math.isnan(e.interpolate_cell(z,.25,.5)))

    def test_absolute_centres_identical_in_nested_windows(self):
        small=list(e.coordinates(100,200,1))
        wide=list(e.coordinates(100,200,2))
        self.assertEqual(small,[(x[1:4],y[1:4]) for x,y in wide[1:4]])

    def test_nested_comparison_detects_change(self):
        wide=[[1000.]*e.multi.SIZE for _ in range(e.multi.SIZE)]
        narrow=[[1000.]*e.dem.SIZE for _ in range(e.dem.SIZE)]
        self.assertEqual(e.compare_windows(wide,narrow)["state"],"PASS")
        narrow[0][0]+=.01
        self.assertEqual(e.compare_windows(wide,narrow)["state"],"REVIEW")
        narrow[0][0]=float("nan")
        self.assertEqual(e.compare_windows(wide,narrow)["state"],"UNKNOWN")
