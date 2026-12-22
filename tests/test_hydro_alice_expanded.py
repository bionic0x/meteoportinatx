from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hydro_alice_expanded as a

class Expanded(unittest.TestCase):
    def test_soil(self):
        for p in a.PROPS:
            for d in a.native.DEPTHS:
                q=parse_qs(urlsplit(a.soil_url(p,"GetCoverage",d)).query)
                self.assertEqual(q["COVERAGEID"],[f"{p}_{d[0]}-{d[1]}cm_mean"])
                self.assertEqual(q["SUBSET"],["x(877250,881250)","y(4350750,4354250)"])
    def test_ortho(self):
        for y in a.SERVICES:
            u=urlsplit(a.ortho_url(y));q=parse_qs(u.query)
            self.assertEqual(u.netloc,"ideib.caib.es")
            self.assertEqual(q["bbox"],["370750,4327250,373500,4330500"])
            self.assertEqual(q["size"],["2750,3250"])
    def test_reject(self):
        with self.assertRaises(ValueError):a.soil_url("invalid","GetCapabilities")
        with self.assertRaises(ValueError):a.ortho_url("1977")
