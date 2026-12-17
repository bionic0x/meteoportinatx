import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_remontes as r

def way(i,tags,ids,coords):
    return {"type":"way","id":i,"tags":tags,"nodes":ids,
            "geometry":[{"lon":x,"lat":y} for x,y in coords]}

class LiftGraph(unittest.TestCase):
    def test_identity_not_proximity(self):
        boundary=way(860985207,{"name":"Ax 3 Domaines"},[10,11,12,13,10],
                     [(1,42),(3,42),(3,44),(1,44),(1,42)])
        piste=way(1,{"piste:type":"downhill"},[1,2],[(1.5,43),(2,43)])
        lift=way(2,{"aerialway":"chair_lift"},[2,3],[(2,43),(2.5,43)])
        separate=way(3,{"aerialway":"gondola"},[4,5],[(2,43),(2.5,43)])
        out=r.build({"elements":[boundary,piste,lift,separate]})
        self.assertEqual(out["summary"]["lift_ways"],2)
        self.assertEqual(out["summary"]["shared_lift_endpoint_records"],1)
        self.assertTrue(all(w["operational_status"] is None for w in out["ways"]))
    def test_missing_boundary(self):
        with self.assertRaises(ValueError):
            r.build({"elements":[]})
