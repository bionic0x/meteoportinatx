import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_precipitation_snow import simulate
from alp_h10_p5_stability_replay import build
from alp_surface_energy import SIGMA

POLICY=dict(ri_cap=.2,wind_floor=0.,z0=.001)


class StabilityReplay(unittest.TestCase):
    def forcing(self,t=-2.,u=2.,lw=250.):
        return [(0.,lw)]*24,{h:(t,t-1.,800.,u,0.) for h in range(0,73,3)}
    def intervals(self):
        return [{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
    def test_default_unchanged(self):
        r,a=self.forcing()
        args=(r,a,self.intervals())
        kw=dict(mode="assume_liquid_at_0c",dt=300)
        self.assertEqual(simulate(*args,**kw),simulate(*args,**kw,stability=None))
    def test_supported_mass_and_energy(self):
        r,a=self.forcing(t=-2.,u=2.,lw=220.)
        x=simulate(r,a,self.intervals(),mode="assume_liquid_at_0c",dt=300,stability=POLICY)
        self.assertTrue(x["complete"])
        self.assertEqual(sum(x["stability"]["regime_seconds"].values()),72*3600)
        self.assertGreater(x["stability"]["stable_cap_seconds"],0)
        self.assertAlmostEqual(x["totals"]["natural_mass"],6.)
        self.assertAlmostEqual(x["totals"]["rain"],1.2)
        self.assertLess(abs(x["mass_residual_kg_m2"]),1e-8)
        self.assertLess(abs(x["energy_residual_j_m2"]),1e-4)
    def test_unsupported_stops_before_deposition(self):
        r,a=self.forcing(t=-10.,u=0.)
        x=simulate(r,a,self.intervals(),mode="assume_liquid_at_0c",dt=120,stability=POLICY)
        self.assertFalse(x["complete"])
        self.assertEqual(x["termination"],"UNSUPPORTED_CALM_UNSTABLE")
        self.assertEqual(x["elapsed_seconds"],0)
        self.assertEqual(x["totals"]["natural_mass"],0.)
        self.assertEqual(x["totals"]["rain"],0.)
        self.assertEqual(x["stability"]["unsupported_step"]["elapsed_seconds"],0)
        self.assertAlmostEqual(x["snow_transfer_residual_mm"],0.)
    def test_invalid_policy(self):
        r,a=self.forcing()
        with self.assertRaises(ValueError):
            simulate(r,a,self.intervals(),mode="omit_non_snow",dt=300,stability={"ri_cap":.2})
    def test_incomplete_matrix_rejected(self):
        r,a=self.forcing()
        with self.assertRaises(ValueError):
            build(r,a,{})
