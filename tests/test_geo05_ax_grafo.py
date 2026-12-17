import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_grafo as ag


def way(i, coords, tags, nodes=None):
    e={"type":"way","id":i,"tags":tags,"geometry":[{"lon":x,"lat":y} for x,y in coords]}
    if nodes is not None:
        e["nodes"]=nodes
    return e


class AxGraph(unittest.TestCase):
    def test_connections_without_snapping(self):
        boundary=way(1,[(0,0),(2,0),(2,2),(0,2),(0,0)],{"landuse":"winter_sports","name":"Ax 3 Domaines"})
        a=way(2,[(.5,.5),(1,1)],{"piste:type":"downhill"},[10,11])
        b=way(3,[(1,1),(1.5,1.5)],{"piste:type":"downhill"},[11,12])
        c=way(4,[(1.5,1.5),(1.8,1.8)],{"aerialway":"chair_lift"},[20,21])
        r=ag.graph([boundary,a,b,c])
        self.assertEqual(r["counts"],{"piste":2,"lift":1})
        self.assertEqual([len(g) for g in r["shared_node_components"]],[2,1])
        self.assertEqual([len(g) for g in r["geometric_candidate_components"]],[3])
        self.assertIsNone(r["directed_routing"])
        self.assertIsNone(r["operational_opening"])

    def test_missing_boundary(self):
        with self.assertRaises(ValueError):
            ag.graph([])


if __name__=="__main__":
    unittest.main()
