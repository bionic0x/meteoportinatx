import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_donor_reconstruction import reconstruct

class DonorModel(unittest.TestCase):
    def setUp(self):
        self.target={"lat":42.7,"lon":1.8,"z_m":1600,"regime":"MIXED"}
        self.cells=((42.69,1.79),(42.69,1.81),(42.71,1.8))
        self.tri=[{"cell":c,"weight":w,"terrain_m":1500} for c,w in zip(self.cells,(.25,.25,.5))]
        self.profiles={}
        for i,c in enumerate(self.cells):
            col={h:{"t_c":-3.+i,"native_tw_c":-4.+i,"rh_qc":80.,"pressure_pa":90000.-h*10,"pressure_support":"NATIVE_LEVEL"} for h in (75,100,150)}
            self.profiles[c]={"grid":"0025","cycle":"cycle","valid_at":"valid","regime":"MIXED","source_verified":True,"terrain_m":1500,"column":col}
        self.kw={"grid":"0025","cycle":"cycle","valid_at":"valid","datum_verified":True,"regime_verified":True,"offset_m":0}

    def run_model(self,**changes):
        return reconstruct(self.tri,self.profiles,self.target,**{**self.kw,**changes})

    def test_convex_model(self):
        a=self.run_model()
        self.assertEqual(a["state"],"EXPERIMENTAL_DONOR_INTERPOLATION")
        self.assertAlmostEqual(a["values"]["t_c"],-1.75)
        self.assertAlmostEqual(a["values"]["native_tw_c"],-2.75)
        self.assertFalse(a["operational"])
        self.assertIsNone(a["snowmaking_decision"])

    def test_gates(self):
        for k in ("datum_verified","regime_verified"):
            self.assertEqual(self.run_model(**{k:False})["state"],"UNKNOWN")
        self.assertEqual(self.run_model(offset_m=30)["state"],"UNKNOWN")
        self.profiles[self.cells[0]]["regime"]="INVERSION"
        self.assertEqual(self.run_model()["reason"],"MISSING_COMMON_DONOR")

    def test_no_outside_extrapolation(self):
        self.target["lon"]+=.01
        self.assertEqual(self.run_model()["state"],"UNKNOWN")
