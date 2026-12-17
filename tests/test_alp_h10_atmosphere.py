import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_atmosphere import adapt
from alp_surface_energy import LS

class AtmosphereTests(unittest.TestCase):
    def row(self,**kw):
        return dict(air_c=-2,dewpoint_c=-5,pressure_pa=80000,wind_ms=3,
                    shortwave_w_m2=100,longwave_w_m2=250,solid_kg_m2=1,rain_kg_m2=0)|kw
    def run_case(self,**kw):
        return adapt(self.row(**kw),surface_c=0,albedo=.8,transfer_coefficient=.002,ground_w_m2=0)
    def test_signs(self):
        e=self.run_case()["energy"]
        self.assertLess(e["sensible"],0)
        self.assertLess(e["latent"],0)
        self.assertAlmostEqual(e["latent"]*3600,e["vapor_kg"]*LS)
    def test_calm(self):
        e=self.run_case(wind_ms=0)["energy"]
        self.assertEqual(e["sensible"],0)
        self.assertEqual(e["latent"],0)
    def test_missing_radiation(self):
        with self.assertRaises(ValueError):
            self.run_case(longwave_w_m2=None)
    def test_rain(self):
        with self.assertRaises(ValueError):
            self.run_case(rain_kg_m2=1)
    def test_units(self):
        with self.assertRaises(ValueError):
            self.run_case(pressure_pa=800)
    def test_dewpoint(self):
        with self.assertRaises(ValueError):
            self.run_case(dewpoint_c=2)
