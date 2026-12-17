import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_mesh import mesh_grid,layers


class TestAlpMesh(unittest.TestCase):
    def test_decimation(self):
        self.assertEqual(mesh_grid([[1,2,3],[4,5,6],[7,8,9]]),(2,2,[1,3,7,9]))

    def test_missing(self):
        self.assertEqual(mesh_grid([[1,float("nan"),float("nan")]],2),(2,1,[1,None]))

    def test_empty(self):
        with self.assertRaises(ValueError):
            mesh_grid([[float("nan")]])

    def test_join(self):
        t={"schema":"alp-terrain/1","profiles":[{"kind":"piste","osm_id":"way/1","samples":[{"x":1,"y":2,"elevation_m":3,"distance_m":0}]}]}
        e={"schema":"alp-exposure/1","profiles":[{"kind":"piste","osm_id":"way/1","samples":[{"distance_m":0,"direct":{d:{"shaded_mj_m2":2} for d in ("21dec","15feb","20mar")},"sx_deg":[0]*16}]}]}
        self.assertEqual(layers(t,e)[0]["solar"],[[2,2,2]])
        e["profiles"][0]["samples"][0]["distance_m"]=1
        with self.assertRaises(ValueError):
            layers(t,e)
