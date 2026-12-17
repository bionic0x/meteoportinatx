import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_wind import components,sensitivity,build


class TestAlpWind(unittest.TestCase):
    def test_along(self):
        a,b=components(80,0,180)
        self.assertAlmostEqual(a,80)
        self.assertAlmostEqual(b,0)

    def test_cross(self):
        a,b=components(80,90,0)
        self.assertAlmostEqual(a,0)
        self.assertAlmostEqual(b,80)

    def test_diagonal(self):
        a,b=components(80,45,0)
        self.assertAlmostEqual(a,b)
        self.assertAlmostEqual(a*a+b*b,6400)

    def test_curved_line(self):
        samples=[{"x":0,"y":0},{"x":0,"y":100},{"x":100,"y":100}]
        r=sensitivity(samples,80,0)
        self.assertEqual(r["max_cross_kmh"],80)
        self.assertEqual(r["max_along_kmh"],80)
        self.assertEqual(r["mean_abs_cross_kmh"],40)

    def test_hash_gate(self):
        t={"schema":"alp-terrain/1","crs":"EPSG:32631","source":{"capture_sha256":"a"}}
        c={"schema":"alp-lift-crosswalk/1","source":{"capture_sha256":"b"}}
        with self.assertRaises(ValueError):
            build(t,c,[80],[0])

    def test_no_operational_state(self):
        t={"schema":"alp-terrain/1","crs":"EPSG:32631","source":{"capture_sha256":"a"},
           "profiles":[{"kind":"aerialway","osm_id":"way/1",
                        "samples":[{"x":0,"y":0},{"x":0,"y":100}]}]}
        c={"schema":"alp-lift-crosswalk/1","source":{"capture_sha256":"a"},"results":[]}
        r=build(t,c,[80],[90])["profiles"][0]
        self.assertIsNone(r["closure_probability"])
        self.assertIsNone(r["certified_limit_kmh"])
        self.assertEqual(r["scenarios"][0]["max_cross_kmh"],80)

    def test_invalid_wind(self):
        with self.assertRaises(ValueError):
            components(-10,90,0)
