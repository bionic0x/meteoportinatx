import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_grafo as g

def way(i, coords):
    return {"properties":{"capa":"pista","osm_id":str(i)},
            "geometry":{"coordinates":coords}}

class Graph(unittest.TestCase):
    def test_exact_connections(self):
        r=g.build([way(1,[(1,42),(2,42)]),way(2,[(2,42),(3,42)]),
                   way(3,[(2.00001,42),(4,42)])])
        self.assertEqual(r["summary"]["components"],2)
        self.assertEqual(r["summary"]["vertices"],5)
        self.assertIsNone(r["summary"]["lifts"])
    def test_crossings_not_inferred(self):
        r=g.build([way(1,[(1,42),(3,42)]),way(2,[(2,41),(2,43)])])
        self.assertEqual(r["summary"]["components"],2)
    def test_direction_unknown_and_duplicate(self):
        f=way(1,[(1,42),(2,42)])
        self.assertEqual(g.build([f])["edges"][0]["dem_direction_hint"],"UNKNOWN")
        self.assertEqual(g.build([f],lambda p:2000-100*p[0])["edges"][0]["dem_direction_hint"],"u_to_v")
        with self.assertRaises(ValueError):
            g.build([f,f])
