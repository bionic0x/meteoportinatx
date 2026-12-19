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


    def test_manufactured_heterogeneous_transient(self):
        # Prescribe the exact new state; derive old state from independent
        # hand-calculated interface resistances and the discrete energy law.
        dt = 120.
        target = [-8., -5., -3.]
        masses = [20., 30., 80.]
        # Thicknesses .1, .1, .2 m, conductivities .2, .3, .4 W/m/K.
        r01 = .1 / .4 + .1 / .6
        r12 = .1 / .6 + .2 / .8
        q01 = (target[0] - target[1]) / r01
        q12 = (target[1] - target[2]) / r12
        surface, ground = 12., -7.
        net = [surface - q01, q01 - q12, q12 + ground]
        old = [t - dt * q / (m * 2100.) for t, q, m in zip(target, net, masses)]
        layers = [self.layer(old[0]), self.layer(old[1], 30., 300., .3),
                  self.layer(old[2], 80., 400., .4)]
        out = advance(layers, surface_flux_w_m2=surface,
                      ground_flux_w_m2=ground, dt_seconds=dt)
        self.assertEqual(out["status"], "CONDITIONAL_DRY")
        for layer, expected in zip(out["layers"], target):
            self.assertAlmostEqual(layer["temperature_c"], expected, places=10)
        for actual, expected in zip(out["interface_flux_w_m2"], (q01, q12)):
            self.assertAlmostEqual(actual, expected, places=10)

    def test_heterogeneous_steady_conduction(self):
        # Equal/opposite boundary fluxes and T drops q * R at each interface.
        q = 3.
        top = -3.
        middle = top - q * (.1 / .4 + .1 / .6)
        bottom = middle - q * (.1 / .6 + .2 / .8)
        layers = [self.layer(top), self.layer(middle, 30., 300., .3),
                  self.layer(bottom, 80., 400., .4)]
        for dt in (60, 120, 300):
            out = advance(layers, surface_flux_w_m2=q,
                          ground_flux_w_m2=-q, dt_seconds=dt)
            self.assertEqual(out["status"], "CONDITIONAL_DRY")
            for before, after in zip(layers, out["layers"]):
                self.assertAlmostEqual(before["temperature_c"], after["temperature_c"], places=10)
            for flux in out["interface_flux_w_m2"]:
                self.assertAlmostEqual(flux, q, places=10)
            self.assertAlmostEqual(out["external_energy_j_m2"], 0.)

    def test_zero_temperature_boundary_no_silent_clipping(self):
        layers = [self.layer(0.)]
        zero = advance(layers, surface_flux_w_m2=0.,
                       ground_flux_w_m2=0., dt_seconds=120)
        self.assertEqual(zero["status"], "CONDITIONAL_DRY")
        self.assertEqual(zero["layers"][0]["temperature_c"], 0.)
        cold = advance(layers, surface_flux_w_m2=-1e-8,
                       ground_flux_w_m2=0., dt_seconds=120)
        self.assertEqual(cold["status"], "CONDITIONAL_DRY")
        self.assertLess(cold["layers"][0]["temperature_c"], 0.)
        warm = advance(layers, surface_flux_w_m2=1e-8,
                       ground_flux_w_m2=0., dt_seconds=120)
        self.assertEqual(warm["status"], "UNKNOWN_OUTSIDE_DRY_DOMAIN")
        self.assertEqual(warm["advanced_seconds"], 0)
        self.assertIsNone(warm["layers"])
        self.assertEqual(layers[0]["temperature_c"], 0.)
