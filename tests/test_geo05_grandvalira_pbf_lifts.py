import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_pbf_lifts import verify, classify, NAME, spatial

RING=[(1.62,42.53),(1.72,42.53),(1.72,42.57),(1.62,42.57),(1.62,42.53)]


def way(i,tags,nodes,coords):
    return {"id":i,"tags":tags,"nodes":nodes,"coords":coords}


class PbfTests(unittest.TestCase):
    def test_exact_nodes_not_nearby(self):
        a=(1.65,42.55);b=(1.66,42.56);c=(1.67,42.56)
        d=classify([way(1,{"aerialway":"chair_lift"},[10,11],[a,b]),
                    way(2,{"piste:type":"downhill"},[11,12],[b,c]),
                    way(3,{"piste:type":"downhill"},[99,13],[a,c])],RING)
        self.assertEqual(d["summary"]["lift_ways"],1)
        self.assertEqual(d["summary"]["shared_endpoint_records"],1)
        self.assertEqual(d["endpoint_connections"][0]["shared_piste_ways"],[])
        self.assertEqual(d["endpoint_connections"][1]["shared_piste_ways"],[2])
        self.assertIsNone(d["endpoint_connections"][1]["transfer_permission"])

    def test_boundary_and_missing(self):
        a=(1.65,42.55);b=(1.74,42.55)
        self.assertEqual(spatial([a,b],RING),"MIXED_VERTICES")
        d=classify([way(1,{"aerialway":"chair_lift"},[1,2],[a,None]),
                    way(2,{"aerialway":"gondola","disused":"yes"},[1,2],[a,b])],RING)
        self.assertEqual(d["summary"]["lift_ways"],0)
        self.assertEqual(d["excluded"]["missing_node_geometry_extractwide"],1)
        self.assertEqual(d["excluded"]["lifecycle"],1)

    def test_digest_identity(self):
        raw=b"fixture"
        md5=hashlib.md5(raw,usedforsecurity=False).hexdigest()
        self.assertEqual(verify(raw,(md5+"  "+NAME+"\n").encode()),hashlib.sha256(raw).hexdigest())
        with self.assertRaises(ValueError):
            verify(b"wrong",(md5+"  "+NAME).encode())
