import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_wet_produced_input import deposit, step, replay, CI, LF
from geo05_grandvalira_liquid_retention import state, advance


def inputs(n=0.,nt=-8.,p=0.,pt=0.,f=0.):
    return dict(natural_mass=n,natural_temp=nt,produced_mass=p,produced_temp=pt,produced_liquid_fraction=f)


class WetProducedTests(unittest.TestCase):
    def test_cold_analytic_mixture(self):
        m,e,d=deposit(25.,-25*5*CI,**inputs(n=3.,p=6.,f=.15))
        self.assertAlmostEqual(m,34.)
        self.assertAlmostEqual(e,-12300.)
        self.assertAlmostEqual(state(m,e)[2],-12300/(34*CI))
        self.assertAlmostEqual(d["mix_refreeze"],.9)
        self.assertAlmostEqual(d["produced_enthalpy"],.9*LF)

    def test_wet_mixture_retention(self):
        m,e,d=step(25.,.5*LF,0.,0.,0.,0.,.02,120,**inputs(p=6.,f=.30))
        expected=(2.3-.02*31)/.98
        self.assertAlmostEqual(d["drain"],expected)
        self.assertAlmostEqual(state(m,e)[1],.02*m)
        self.assertAlmostEqual(m,31-expected)
        self.assertAlmostEqual(d["mix_refreeze"],0.)

    def test_dry_solid_analytic(self):
        m,e,d=deposit(25.,-25*5*CI,**inputs(n=3.,p=6.,pt=-2.))
        self.assertEqual(m,34.)
        self.assertEqual(e,-161*CI)
        self.assertEqual(d["produced_liquid_input"],0.)

    def test_no_deposition_matches_kernel(self):
        a,b,d=advance(25.,.5*LF,80.,.01,.1,4.,.05,120)
        x,y,c=step(25.,.5*LF,80.,.01,.1,4.,.05,120,**inputs())
        self.assertEqual((a,b),(x,y))
        self.assertEqual(d,{k:c[k] for k in d})

    def test_invalid_phase_and_missing(self):
        for i in (inputs(p=1.,pt=-1.,f=.1),inputs(p=1.,f=1.),inputs(p=-1.),
                  inputs(p=1.,f=None),inputs(p=1.,f=float("nan")),inputs(n=1.,nt=1.)):
            with self.assertRaises(ValueError):
                deposit(25.,0.,**i)

    def test_synthetic_replay(self):
        d=replay()
        self.assertFalse(d["operational"])
        self.assertEqual(len(d["scenarios"]),24)
        self.assertLess(d["checks"]["mass"],1e-8)
        self.assertLess(d["checks"]["energy"],1e-5)
        for cap in (.02,.05):
            a=d["scenarios"][f"cold;f=0.15;cap={cap:g}"]["120s"]
            self.assertAlmostEqual(a["final_swe_kg_m2"],34.)
            self.assertAlmostEqual(a["final_temp_c"],-12300/(34*CI))
            self.assertAlmostEqual(a["totals"]["produced_liquid_input"],.9)
            self.assertAlmostEqual(a["totals"]["mix_refreeze"],.9)
            self.assertIsNone(a["remaining_mass_by_origin"])
