import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_horizon import AZ,horizon,sky_view_horizontal,summarize


class HorizonTests(unittest.TestCase):
    def test_flat_and_ridge(self):
        self.assertEqual(horizon(2000,[30,60],[2000,1990],5000),0)
        self.assertGreater(horizon(2000,[30,60],[2000,2060],5000),44.9)

    def test_missing_and_radius(self):
        self.assertEqual(horizon(2000,[30,6000],[2000,None],5000),0)
        self.assertIsNone(horizon(2000,[30,6000],[2000,None],10000))

    def test_horizontal_sky_view(self):
        self.assertAlmostEqual(sky_view_horizontal([60]*len(AZ)),.25)
        self.assertIsNone(sky_view_horizontal([None]*len(AZ)))

    def test_monotonic_radius(self):
        r={"radii":{"5000":{"horizon_deg":[0]*len(AZ),"sky_view_horizontal":1},
                     "10000":{"horizon_deg":[60]*len(AZ),"sky_view_horizontal":.25}}}
        self.assertAlmostEqual(summarize([r])["radius_sensitivity"]["max_svf_reduction"],.75)
