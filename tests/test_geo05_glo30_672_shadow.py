import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_glo30_672_shadow import validate_roster, nearest_wcs, valid_z, verify_original


def roster():
    return {"ax":{"assets":[{"osm_id":f"node/{i}","lat":42.7,"lon":1.8} for i in range(141)]},
            "baqueira":{"assets":[{"osm_id":f"node/{i}","lat":42.7,"lon":.9} for i in range(141,672)]}}


class Contract(unittest.TestCase):
    def test_exact_roster(self):
        self.assertEqual(len(validate_roster(roster())),672)

    def test_duplicate_and_outside(self):
        d=roster(); d["baqueira"]["assets"][0]["osm_id"]="node/0"
        with self.assertRaises(ValueError):
            validate_roster(d)
        d=roster(); d["ax"]["assets"][0]["lat"]=float("nan")
        with self.assertRaises(ValueError):
            validate_roster(d)

    def test_native_cell_support(self):
        field={"coords":[(42.7,1.8),(42.7,1.81)],"values":[1500.,1600.]}
        self.assertEqual(nearest_wcs(field,42.701,1.801,.01)["native_terrain_m"],1500.)
        self.assertIsNone(nearest_wcs(field,42.72,1.81,.01))
        self.assertIsNone(nearest_wcs(None,42.7,1.81,.01))
        self.assertFalse(valid_z(float("nan")))

    def test_original_integrity(self):
        import hashlib
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"tile";p.write_bytes(b"abc")
            verify_original(p,("test",3,hashlib.sha256(b"abc").hexdigest()))
            with self.assertRaises(ValueError):
                verify_original(p,("test",3,"0"*64))
