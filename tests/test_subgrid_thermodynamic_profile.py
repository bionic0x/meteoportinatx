import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import subgrid_thermodynamic_profile as m
def row(t,tw,p):
    return {"t_c":t,"native_tw_c":tw,"pressure_pa":p,"rh_qc":90.,"pressure_support":"NATIVE_LEVEL"}
class Contract(unittest.TestCase):
    def test_datum_gate(self):
        c={10:row(-1,-2,80000),20:row(-2,-3,79900)}
        self.assertEqual(m.site_envelope(c,1000,1015,1)["reason"],"DATUM_NOT_VERIFIED")
        r=m.site_envelope(c,1000,1015,1,True)
        self.assertEqual(r["state"],"CONDITIONAL_INTERPOLATION")
        self.assertEqual(r["thresholds"]["-2.0"],"ELIGIBLE")
    def test_no_extrapolation_or_bridge(self):
        c={10:row(-1,-2,80000),35:row(-2,-3,79900)}
        self.assertIsNone(m.at(c,15))
        self.assertIsNone(m.at(c,2))
        self.assertEqual(m.site_envelope(c,1000,1010,1,True)["state"],"UNKNOWN")
    def test_no_surface_pressure_proxy(self):
        a=row(-1,-2,80000);a["pressure_support"]="SURFACE_PROXY"
        self.assertIsNone(m.mix(a,row(-2,-3,79900),15,10,20))
