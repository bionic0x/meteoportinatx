import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_m2hr_adjacent import envelope, combined

class Robust(unittest.TestCase):
    def test_internal_knot_extremum(self):
        r=envelope((20,35,50),(1000,1015,1030),(270,280,270),1015,2)
        self.assertEqual(r["state"],"EXPERIMENTAL_ROBUST")
        self.assertAlmostEqual(r["range_c"][1],280-273.15)
        self.assertEqual(r["segments_m"],[[20,35],[35,50]])
    def test_reject_outside_missing_or_nonadjacent(self):
        for args in [((10,20),(1000,1010),(270,280),1000,.5),
                     ((20,35,50),(1000,None,1030),(270,280,270),1015,2),
                     ((20,50),(1000,1030),(270,280),1015,2),
                     ((20,35),(1015,1000),(270,280),1010,2)]:
            self.assertEqual(envelope(*args)["state"],"UNKNOWN")
    def test_coordinate_sensitivity(self):
        r=combined((10,20),(1097.950068,1107.950071),(278,277),1098,0)
        self.assertEqual(r["gp"]["state"],"EXPERIMENTAL_ROBUST")
        self.assertEqual(r["state"],"UNKNOWN")
        self.assertIsNone(r["envelope_c"])
    def test_wide_gap(self):
        self.assertEqual(envelope((20,35),(1000,1200),(270,280),1100,2)["state"],"UNKNOWN")
