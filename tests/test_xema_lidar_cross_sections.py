import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from xema_lidar_cross_sections import destination, describe, distance

class CrossSection(unittest.TestCase):
    def test_distance(self):
        for b in (0,90,180,270):
            p=destination(42,1.8,b,500)
            self.assertAlmostEqual(distance((42,1.8),p),500,delta=1)
    def test_missing(self):
        self.assertEqual(describe([])["state"],"UNKNOWN")
    def test_constant_plane(self):
        rows=[{"direction":n,"state":"VALID","sample_lat":p[0],"sample_lon":p[1],"elevation_m":1000} for n,p in [("N",(42.01,2)),("S",(41.99,2)),("E",(42,2.01)),("W",(42,1.99))]]
        self.assertEqual(describe(rows)["cross_section_slope_deg"],0)
