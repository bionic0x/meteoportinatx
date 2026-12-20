import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h11_dry_boundaries import step, replay
from alp_surface_energy import SIGMA


class DryBoundaries(unittest.TestCase):
    def layer(self,t=-5.):
        return {"mass_kg_m2":20.,"density_kg_m3":200.,"conductivity_w_m_k":.2,"temperature_c":t}

    def forcing(self):
        return dict(dt_seconds=300,air_c=-5.,sw_down_w_m2=0.,
                    lw_down_w_m2=SIGMA*268.15**4,albedo=.8,emissivity=.99,
                    sensible_w_m2_k=8.,soil_c=-5.,soil_resistance_m2_k_w=.1)

    def test_isothermal_equilibrium(self):
        r=step([self.layer()],**self.forcing())
        self.assertAlmostEqual(r["skin_temperature_c"],-5.)
        self.assertAlmostEqual(r["layers"][0]["temperature_c"],-5.)
        self.assertAlmostEqual(r["external_energy_j_m2"],0.)

    def test_implicit_basal_warming(self):
        r=step([self.layer()],**{**self.forcing(),"soil_c":-1.})
        self.assertGreater(r["basal_conduction_w_m2"],0.)
        self.assertGreater(r["layers"][0]["temperature_c"],-5.)
        self.assertLess(abs(r["energy_residual_j_m2"]),1e-6)
        self.assertLess(abs(r["surface_energy_residual_w_m2"]),1e-8)

    def test_skin_not_bulk(self):
        r=step([self.layer()],**{**self.forcing(),"air_c":-10.})
        self.assertLess(r["skin_temperature_c"],r["layers"][0]["temperature_c"])
        self.assertLess(r["surface_conduction_w_m2"],0.)

    def test_melting_boundary_rejected(self):
        r=step([self.layer()],**{**self.forcing(),"sw_down_w_m2":1000.})
        self.assertEqual(r["status"],"UNKNOWN_OUTSIDE_DRY_DOMAIN")
        self.assertEqual(r["advanced_seconds"],0)

    def test_invalid_flux(self):
        with self.assertRaises(ValueError):
            step([self.layer()],**{**self.forcing(),"sw_down_w_m2":-1.})

    def test_trajectory(self):
        runs=replay()["runs"]
        self.assertEqual(len(runs),3)
        self.assertTrue(all(abs(x["energy_residual_j_m2"])<1e-5 for x in runs))
        self.assertTrue(all(x["max_skin_residual_w_m2"]<1e-8 for x in runs))
