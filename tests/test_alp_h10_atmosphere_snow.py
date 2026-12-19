import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_surface_energy import CI, LS, SIGMA, Pack, step, step_solid_vapor
from alp_h10_atmosphere_snow import advance


class AtmosphereSnow(unittest.TestCase):
    def flux(self, vapor):
        return dict(sw=0.,lw=SIGMA*268.15**4,albedo=.8,
                    sensible=-vapor*LS/300,latent=vapor*LS/300,ground=0.,
                    vapor_kg=vapor,dt=300)
    def test_sublimation_enthalpy(self):
        p=Pack(100.,0.,100.*CI*5)
        end,l=step_solid_vapor(p,**self.flux(-.1))
        self.assertAlmostEqual(end.ice,99.9)
        self.assertAlmostEqual(end.cold,99.9*CI*5)
        self.assertAlmostEqual(l["solid_mass_enthalpy_j_m2"],1050.)
        self.assertAlmostEqual(l["energy_residual_j_m2"],0.)
    def test_deposition_enthalpy(self):
        p=Pack(100.,0.,100.*CI*5)
        end,l=step_solid_vapor(p,**self.flux(.1))
        self.assertAlmostEqual(end.ice,100.1)
        self.assertAlmostEqual(end.cold,100.1*CI*5)
        self.assertAlmostEqual(l["solid_mass_enthalpy_j_m2"],-1050.)
    def test_legacy_rejects_cold_vapor(self):
        with self.assertRaises(ValueError):
            step(Pack(100.,0.,100.*CI*5),surface_c=-5.,rain_heat=0.,**self.flux(-.1))
    def test_wet_rejects_vapor(self):
        with self.assertRaises(ValueError):
            step_solid_vapor(Pack(100.,1.,0.),**self.flux(-.1))
    def test_coupled_closure(self):
        end,l=advance(Pack(100.,0.,100.*CI*5),air_c=-2.,dewpoint_c=-10.,
                        pressure_hpa=800.,wind_ms=3.,transfer_coefficient=.002,
                        sw=30.,lw=250.,albedo=.8,ground=0.,dt=300)
        self.assertLess(end.ice,100.)
        self.assertLess(l["vapor_kg_m2"],0.)
        self.assertAlmostEqual(l["mass_residual_kg_m2"],0.)
        self.assertAlmostEqual(l["energy_residual_j_m2"],0.)
    def test_exhaustion_rejected(self):
        with self.assertRaises(ValueError):
            step_solid_vapor(Pack(.1,0.,.1*CI*5),**self.flux(-.1))
