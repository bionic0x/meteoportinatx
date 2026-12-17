import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_terrain import profile, sample_line, terrain_slope, strict_horizon


class TestAlpTerrain(unittest.TestCase):
    def test_spacing_and_vertex(self):
        r=sample_line([(0,0),(40,0),(40,30)])
        self.assertEqual(r[-1],(70,40,30))
        self.assertTrue(all(b[0]-a[0]<=30 for a,b in zip(r,r[1:])))
        self.assertIn((40,40,0),r)

    def test_plane(self):
        slope,aspect=terrain_slope(lambda x,y: 2000+x,0,0)
        self.assertAlmostEqual(slope,45)
        self.assertAlmostEqual(aspect,270)

    def test_missing(self):
        r=profile([(0,0),(60,0)],lambda x,y: None if x==30 else 2000+x)
        self.assertAlmostEqual(r["elevation_coverage"],2/3)
        self.assertIsNone(r["relief_range_m"])
        self.assertIsNone(r["endpoint_delta_m"])
        self.assertIsNone(r["operational_direction"])

    def test_flat(self):
        r=profile([(0,0),(60,0)],lambda x,y: 2000)
        self.assertEqual(r["relief_range_m"],0)
        self.assertEqual(r["median_sampled_slope_deg"],0)
        self.assertIsNone(r["samples"][0]["aspect_deg"])
        self.assertIsNone(r["lift_clearance_m"])

    def test_horizon_missing(self):
        self.assertIsNone(strict_horizon(lambda x,y: None,0,0,2000,0))

    def test_step_invalid(self):
        with self.assertRaises(ValueError):
            sample_line([(0,0),(1,1)],math.nan)
