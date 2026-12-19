import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_shadow import horizon_at, solar_terms, paired
from geo05_grandvalira_solar import solar_geometry


class ShadowTests(unittest.TestCase):
    def test_wrap_and_unknown(self):
        a=[0.]*72
        a[-1]=20.
        self.assertAlmostEqual(horizon_at(a,357.5,"linear"),10.)
        self.assertEqual(horizon_at(a,357.5,"upper_bracket"),20.)
        a[0]=None
        self.assertIsNone(horizon_at(a,357.5,"linear"))

    def test_same_geometry_and_full_shadow(self):
        s={"lat":42.56,"lon":1.64,"slope":30,"aspect":180}
        t=datetime(2026,12,21,12,tzinfo=timezone.utc)
        hr={"5000":{"horizon_deg":[0.]*72},"10000":{"horizon_deg":[90.]*72}}
        h,u,v=solar_terms(s,t,hr)
        h0,u0=solar_geometry(s["lat"],s["lon"],t,s["slope"],s["aspect"])
        self.assertAlmostEqual(h,h0)
        self.assertAlmostEqual(u,u0)
        self.assertAlmostEqual(v["5000_linear"],u)
        self.assertEqual(v["10000_linear"],0)
        p=paired(100,30,(h,u,v),.5)
        self.assertAlmostEqual(p["5000_linear"],p["unshadowed"])
        self.assertGreater(p["10000_linear"],0)
        self.assertLess(p["10000_linear"],p["unshadowed"])

    def test_common_support(self):
        self.assertIsNone(paired(100,30,(.5,.5,{"5000_linear":None}),.5))
        self.assertIsNone(paired(None,30,(.5,.5,{"5000_linear":.2}),.5))
