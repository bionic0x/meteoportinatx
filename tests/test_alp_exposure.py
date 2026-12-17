import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_exposure import point,horizon,horizon_at,grid_bearing,stats,build


class TestAlpExposure(unittest.TestCase):
    def test_flat(self):
        r=point(lambda x,y:2000,0,0,42.3,1)
        self.assertTrue(all(v==0 for v in r["sx_deg"]))
        self.assertTrue(all(v==0 for v in r["horizon_deg"]))
        self.assertAlmostEqual(r["direct"]["21dec"]["fraction"],1)

    def test_ridge(self):
        r=point(lambda x,y:2000+0.5*y,0,0,42.3,0)
        self.assertGreater(r["sx_deg"][0],0)
        self.assertLess(r["sx_deg"][8],0)
        self.assertGreater(r["horizon_deg"][0],0)

    def test_missing_outer_radius(self):
        self.assertIsNone(horizon(lambda x,y:None if y>=5000 else 2000,0,0,2000,0))

    def test_circular_interpolation(self):
        a=[0.0]*36
        a[35]=10
        self.assertEqual(horizon_at(a,355),5)
        a[0]=None
        self.assertIsNone(horizon_at(a,355))

    def test_north(self):
        self.assertAlmostEqual(grid_bearing(1,1),45)
        self.assertAlmostEqual(grid_bearing(-1,1),-45)
        self.assertTrue(math.isfinite(grid_bearing(0,1)))

    def test_missing_radiation(self):
        r=point(lambda x,y:2000 if abs(x)<1000 and abs(y)<1000 else None,0,0,42.3,0)
        self.assertIsNone(r["direct"]["21dec"]["shaded_mj_m2"])
        self.assertIsNotNone(r["direct"]["21dec"]["unshaded_mj_m2"])

    def test_stats(self):
        self.assertEqual(stats([None,1,3])["coverage"],2/3)
        self.assertEqual(stats([None,1,3])["median"],2)

    def test_no_operational_inference(self):
        r=build({"schema":"alp-terrain/1","crs":"EPSG:32631","profiles":[{"kind":"piste","osm_id":"way/1",
                 "samples":[{"x":0,"y":0,"distance_m":0}]}]},lambda x,y:point(lambda x,y:2000,x,y,42.3,0))
        self.assertIsNone(r["profiles"][0]["actual_wind_factor"])
        self.assertFalse(r["operational_graph_ready"])
