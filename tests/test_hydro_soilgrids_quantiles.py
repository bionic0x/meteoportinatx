import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hydro_soilgrids_quantiles as q

class Quantiles(unittest.TestCase):
    def test_native_scope(self):
        for prop in q.native.PROPERTIES:
            for depth in q.native.DEPTHS:
                for stat in q.STATS:
                    u=urlsplit(q.coverage_url(prop,"GetCoverage",depth,stat))
                    self.assertEqual(u.netloc,"maps.isric.org")
                    self.assertEqual(parse_qs(u.query)["COVERAGEID"],
                         [f"{prop}_{depth[0]}-{depth[1]}cm_{stat}"])
    def test_reject(self):
        for depth,stat in [((0,10),"mean"),((0,5),"invalid")]:
            with self.assertRaises(ValueError):q.coverage_url("clay","GetCoverage",depth,stat)
    def test_order(self):
        a=[1,4,0];b=[2,3,9];c=[3,5,0]
        self.assertEqual(q.ordered(a,b,c,[True,True,False]),(2,1))
        with self.assertRaises(ValueError):q.ordered(a,b,c,[True])
