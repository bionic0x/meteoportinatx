import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_tilted_sky import tilted_view, paired


class TiltedSkyTests(unittest.TestCase):
    def test_unobstructed_and_closed(self):
        for slope in (0,30,90):
            self.assertAlmostEqual(tilted_view(slope,180,[0.]*72),(1+math.cos(math.radians(slope)))/2)
            self.assertAlmostEqual(tilted_view(slope,180,[90.]*72),0)

    def test_horizontal_constant_horizon(self):
        self.assertAlmostEqual(tilted_view(0,0,[60.]*72),.25)
        self.assertIsNone(tilted_view(0,0,[None]*72))

    def test_aspect_and_bracket(self):
        a=[0. if i<18 or i>54 else 40. for i in range(72)]
        self.assertGreater(tilted_view(60,0,a),tilted_view(60,180,a))
        self.assertLessEqual(tilted_view(60,180,a,"upper_bracket"),tilted_view(60,180,a))

    def test_radiation_separation(self):
        terms=(.5,.5,{"test":.25})
        p=paired(100,0,terms,.5,{"test":.8})
        self.assertAlmostEqual(p["unshadowed"],100)
        self.assertAlmostEqual(p["test_direct"],75)
        self.assertAlmostEqual(p["test_direct_diffuse"],65)
        p=paired(100,0,terms,1.,{"test":.8})
        self.assertAlmostEqual(p["test_direct"],p["test_direct_diffuse"])
        self.assertIsNone(paired(100,0,terms,.5,{"test":None}))
