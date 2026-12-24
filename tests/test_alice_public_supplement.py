"""Offline supplementary transport and catalogue identity checks."""
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs,urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alice_public_supplement as a


class Supplement(unittest.TestCase):
    def test_exact_points(self):
        for t in ("cnig-mdt","cnig-lidar"):
            for p in a.POINTS:
                u=a.cnig_url(t,p)
                self.assertTrue(a.approved(u,t))
                q=parse_qs(urlsplit(u).query)
                self.assertEqual(json.loads(q["coordenadas"][0])["features"][0]["geometry"]["coordinates"],list(p))
                self.assertEqual(q["codSerie"],["MDT01" if t=="cnig-mdt" else "LIDA3"])
        with self.assertRaises(ValueError):
            a.cnig_url("cnig-mdt",(0,0))
    def test_candidate_not_version1(self):
        raw=b'<tr>MDT50CM-ETRS89-H31-0773-1-2-COB3-V1.tif<a href="./detalleArchivo?sec=123"></a></tr><tr>MDT50CM-ETRS89-H31-0773-1-2-COB3-V2.tif<a href="./detalleArchivo?sec=456"></a></tr>'
        q=a.candidates(raw,"cnig-mdt")
        self.assertEqual([x["catalogue_id"] for x in q],["456"])
        self.assertFalse(q[0]["geographic_extent_verified"])
    def test_wmop_exact(self):
        self.assertTrue(a.approved(a.WMOP10_URL,"wmop10"))
        self.assertFalse(a.approved(a.WMOP10_URL.replace("20251010","20251012"),"wmop10"))
