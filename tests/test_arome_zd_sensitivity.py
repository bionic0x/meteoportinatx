import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_zd_sensitivity import rank, robust

class Sensitivity(unittest.TestCase):
    def test_fixed_threshold(self):
        c=[{"delta_m":320.67,"distance_m":395,"key":["ZD",0,0]},{"delta_m":340,"distance_m":8000,"key":["ZD",1,0]}]
        self.assertEqual(rank(c,300),(0,None))
        self.assertEqual(rank(c,350),(1,c[0]))
        self.assertEqual(rank(c,400),(1,c[0]))
    def test_boundary_uncertainty(self):
        self.assertTrue(robust(1098,1097.95,1107.95,0))
        self.assertFalse(robust(1098,1097.95,1107.95,.5))
        self.assertTrue(robust(1050,1000,1100,2))
