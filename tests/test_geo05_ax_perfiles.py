import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_ax_perfiles as ap


class AxProfiles(unittest.TestCase):
    def setUp(self):
        self.nodes={i:{"id":i,"z_m":z} for i,z in enumerate([200,180,185,160,160,None])}
        self.edges=[{"u":a,"v":b,"way":"w","length_m":100} for a,b in [(0,1),(1,2),(2,3),(3,4)]]

    def test_longitudinal_profile(self):
        r=ap.profile(self.edges,self.nodes)
        self.assertEqual(r["endpoint_drop_m"],40)
        self.assertEqual(r["gross_descent_m"],45)
        self.assertEqual(r["gross_ascent_m"],5)
        self.assertEqual(r["mean_endpoint_grade_pct"],10)

    def test_strict_descent_does_not_cross_uphill(self):
        r=ap.descending(self.nodes,self.edges)
        self.assertEqual(r["max_strict_descent_m"],25)
        self.assertEqual(r["eligible_edges"],3)
        self.assertEqual(ap.descending(self.nodes,self.edges,30)["max_strict_descent_m"],None)

    def test_missing_elevation(self):
        r=ap.profile([{"u":4,"v":5,"length_m":100}],self.nodes)
        self.assertFalse(r["complete"])
        self.assertIsNone(r["endpoint_drop_m"])

    def test_multiple_ways_connected(self):
        edges=[{"u":0,"v":1,"way":"a","length_m":100},
               {"u":1,"v":3,"way":"b","length_m":100}]
        r=ap.descending(self.nodes,edges)
        self.assertEqual(r["max_strict_descent_m"],40)
        self.assertEqual([x["way"] for x in r["path"]],["a","b"])


if __name__=="__main__":
    unittest.main()
