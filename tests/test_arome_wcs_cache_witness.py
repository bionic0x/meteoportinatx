import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_cache_witness import request_key,identity,digest
class Contract(unittest.TestCase):
    def test_exact_key(self):
        u="https://public-api.meteofrance.fr/public/arome/1.0/wcs/X/GetCoverage?subset=time(0)"
        self.assertNotEqual(request_key(u),request_key(u.replace("time(0)","time(3600)")))
        with self.assertRaises(ValueError):request_key(u.replace("public-api.meteofrance.fr","example.org"))
    def test_identity(self):
        self.assertEqual(identity(b"abc",3,digest(b"abc")),b"abc")
        with self.assertRaises(ValueError):identity(b"abd",3,digest(b"abc"))
