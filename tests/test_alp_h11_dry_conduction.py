import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h11_dry_conduction import advance, layer_properties, replay


class DryConduction(unittest.TestCase):
    def layer(self,t,m=20.,rho=200.,k=.2):
        return {"mass_kg_m2":m,"density_kg_m3":rho,"conductivity_w_m_k":k,"temperature_c":t}

    def test_isothermal_insulated(self):
        layers=[self.layer(-5.),self.layer(-5.,80.,400.,.4)]
        r=advance(layers,surface_flux_w_m2=0.,ground_flux_w_m2=0.,dt_seconds=300)
        self.assertAlmostEqual(r["layers"][0]["temperature_c"],-5.)
        self.assertAlmostEqual(r["layers"][1]["temperature_c"],-5.)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.)
        self.assertEqual(r["mass_kg_m2"],100.)
        self.assertAlmostEqual(r["depth_m"],.3)

    def test_boundary_signs_and_single_layer(self):
        r=advance([self.layer(-5.)],surface_flux_w_m2=10.,ground_flux_w_m2=5.,dt_seconds=300)
        self.assertAlmostEqual(r["energy_change_j_m2"],4500.)
        self.assertAlmostEqual(r["layers"][0]["temperature_c"],-5.+4500/42000)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.)

    def test_three_layer_local_conservation(self):
        a=[self.layer(-10.),self.layer(-5.,30.,300.,.3),self.layer(-1.,80.,400.,.4)]
        r=advance(a,surface_flux_w_m2=20.,ground_flux_w_m2=-5.,dt_seconds=300)
        self.assertEqual(r["status"],"CONDITIONAL_DRY")
        self.assertLess(abs(r["energy_residual_j_m2"]),1e-6)
        self.assertLess(r["max_layer_residual_j_m2"],1e-6)
        self.assertTrue(all(x<0 for x in r["interface_flux_w_m2"]))
        self.assertEqual(a[0]["temperature_c"],-10.)

    def test_series_resistance(self):
        _,_,_,g,_=layer_properties([self.layer(-5.),self.layer(-2.,80.,400.,.4)])
        self.assertAlmostEqual(g[0],2.)

    def test_phase_crossing_is_unknown(self):
        a=[self.layer(-.01)]
        r=advance(a,surface_flux_w_m2=100.,ground_flux_w_m2=0.,dt_seconds=300)
        self.assertEqual(r["status"],"UNKNOWN_OUTSIDE_DRY_DOMAIN")
        self.assertEqual(r["advanced_seconds"],0)
        self.assertIsNone(r["layers"])
        self.assertEqual(a[0]["temperature_c"],-.01)

    def test_invalid_state(self):
        with self.assertRaises(ValueError):
            layer_properties([self.layer(-1.,rho=1000.)])
        with self.assertRaises(ValueError):
            layer_properties([self.layer(-1.,k=0.)])

    def test_analytical_convergence(self):
        runs=replay()["runs"]
        self.assertLess(runs[2]["max_analytical_error_c"],runs[0]["max_analytical_error_c"])
        self.assertTrue(all(abs(x["energy_residual_j_m2"])<1e-5 for x in runs))
