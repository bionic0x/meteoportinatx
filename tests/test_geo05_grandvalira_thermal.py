import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_thermal import interpolate, plan, diagnose, synthetic  # noqa: E402


class ThermalTests(unittest.TestCase):
    def test_strict_vertical_support(self):
        pts=[(1502,-5,-7),(2000,-2,-4),(2500,-7,-9)]
        self.assertEqual(interpolate(pts,1400),(None,"below_surface"))
        self.assertEqual(interpolate(pts,2700),(None,"above_profile"))
        self.assertEqual(interpolate(pts,1751),((-3.5,-5.5),"interpolated"))
        self.assertEqual(interpolate([(1502,-5,-7),(3100,-10,-12)],2000),(None,"vertical_gap"))

    def test_three_actual_vertices(self):
        nodes=[{"id":i,"lat":42.55,"lon":1.66+i*.001,"z_m":2000+i*100} for i in range(3)]
        pts=[{"node":n["id"],"z_m":n["z_m"],"distance_m":i*100} for i,n in enumerate(nodes)]
        p=plan([],{"nodes":nodes},{"profiles":{"way/1":{"points":pts}}})
        self.assertEqual(len(p["samples"]),3)
        self.assertEqual({s["node"] for s in p["samples"]},{0,1,2})
        w=synthetic(p)
        r=diagnose(p,w)
        self.assertEqual(r["coverage"]["fixture"]["valid"],144)
        self.assertFalse(r["operational"])
        self.assertIsNone(r["production_m3"])

    def test_missing_source_not_zero(self):
        p={"cells":{"1:1":{}},"samples":[{"id":"x","cell":"1:1","z_m":2000}]}
        w={"kind":"SHADOW","times":["2026-12-18T00:00:00+00:00"],"models":{"x":{}}}
        r=diagnose(p,w)
        self.assertEqual(r["rows"][0]["values"],[None])
        self.assertEqual(r["coverage"]["x"]["valid"],0)
        self.assertIsNone(r["opening_probability"])
