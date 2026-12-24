import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_xema_m2s import anchor, verify_geometry, LEVELS


class SurfaceAnchor(unittest.TestCase):
    def row(self):
        return {"sp":91000,"t2m":270,
                "levels":{p:{"t":275-(900-p)*.08,"z":(1300+(900-p)*10)*9.80665}
                          for p in LEVELS if p<910}}

    def test_surface_inversion_preserved(self):
        result=anchor(self.row(),1000,1151)
        self.assertEqual(result["method"],"M2_SURFACE_ANCHOR")
        self.assertTrue(result["layer_inversion"])
        self.assertAlmostEqual(result["temperature_c"],270+5*.5-273.15)

    def test_below_and_gap(self):
        self.assertEqual(anchor(self.row(),1000,1001)["reason"],"BELOW_2M_ANCHOR")
        self.assertEqual(anchor(self.row(),700,900)["reason"],"OUTSIDE_ANCHOR_SUPPORT")

    def test_pressure_branch(self):
        result=anchor(self.row(),1000,1500)
        self.assertEqual(result["method"],"M2_PRESSURE_ONLY")

    def test_mismatch_and_cell(self):
        g={"a":{"cell":(1,2),"height_m":1000}}
        self.assertTrue(verify_geometry(g,g)["verified"])
        self.assertFalse(verify_geometry(g,{"a":{"cell":(1,2),"height_m":1002}})["verified"])
        with self.assertRaises(ValueError):verify_geometry(g,{"a":{"cell":(1,3),"height_m":1000}})


if __name__=="__main__":
    unittest.main()
