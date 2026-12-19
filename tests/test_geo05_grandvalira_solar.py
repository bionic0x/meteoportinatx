import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_solar import solar_geometry, transpose, apply_sx  # noqa: E402


class SolarTests(unittest.TestCase):
    def test_horizontal_identity(self):
        for beam in (0.,.5,1.):
            self.assertAlmostEqual(transpose(100,0,(.5,.5),beam,.8),100)

    def test_sun_and_aspect(self):
        t=datetime(2026,12,21,12,tzinfo=timezone.utc)
        h,s=solar_geometry(42.56,1.64,t,30,180)
        _,n=solar_geometry(42.56,1.64,t,30,0)
        self.assertGreater(s,n)
        self.assertGreater(h,0)

    def test_unknown_and_night(self):
        self.assertIsNone(transpose(None,30,(.5,.5),.5,.8))
        self.assertEqual(transpose(0,30,(0,0),1,.8),0)
        self.assertIsNone(transpose(10,30,(0,0),0,.8))
        self.assertIsNone(transpose(10,30,(.01,.5),.5,.8))
        self.assertIsNone(transpose(800,30,(.1,.5),1,.8))

    def test_unsupported_sx(self):
        t=datetime(2026,12,21,0,tzinfo=timezone.utc)
        s={"sx":{"N":0,"NW":0,"W":0,"S":0},"tpi":-100,"lat":42.56,"lon":1.64}
        v={"t_c":-3,"td_c":-5,"p_hpa":800}
        self.assertIsNone(apply_sx(v,s,3,90,t))
        self.assertIsNone(apply_sx(v,s,None,0,t))
        x,y=apply_sx(v,s,3,0,t)
        self.assertAlmostEqual(x,y)
