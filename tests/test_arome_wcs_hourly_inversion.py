import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_hourly_inversion import inversions,window
class Contract(unittest.TestCase):
    def test_inversion(self):
        r=inversions([0,.1,.3,.2,.1,0,-.1,-.2],[.001]*8)
        self.assertEqual(r["state"],"INVERSION")
        self.assertEqual(r["layers"][0]["top_agl_m"],20)
        self.assertEqual(inversions([0]*8,[.001]*8)["state"],"NO_DETECTED_INVERSION")
        self.assertEqual(inversions([None]*8,[.001]*8)["state"],"UNKNOWN")
    def test_window(self):
        self.assertEqual(window(-3,-2,-2),"SAMPLED_ELIGIBLE")
        self.assertEqual(window(-3,-1,-2),"SAMPLED_INELIGIBLE")
        self.assertEqual(window(-3,None,-2),"UNKNOWN")
