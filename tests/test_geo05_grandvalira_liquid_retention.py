import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_liquid_retention import state, advance, simulate, CI, LF, LV


class LiquidRetentionTests(unittest.TestCase):
    def assert_conservation(self,m,e,mn,en,d):
        self.assertAlmostEqual(mn-m-d["vapor"]-d["rain"]+d["drain"],0.,places=10)
        self.assertAlmostEqual(en-e-d["heat"]-d["vapor_adv"]-d["rain_enthalpy"]+LF*d["drain"],0.,places=6)

    def test_refreeze_before_cooling(self):
        m,e=10.,.2*LF
        mn,en,d=advance(m,e,-LF*.1/100,0.,0.,0.,.05,100)
        self.assertAlmostEqual(state(mn,en)[1],.1)
        self.assertAlmostEqual(d["refreeze"],.1)
        self.assertEqual(state(mn,en)[2],0.)
        self.assert_conservation(m,e,mn,en,d)

    def test_melt_and_capacity_drain(self):
        m,e=10.,.2*LF
        mn,en,d=advance(m,e,.8*LF/100,0.,0.,0.,.05,100)
        self.assertAlmostEqual(d["melt"],.8)
        self.assertAlmostEqual(d["drain"],.5/.95)
        self.assertAlmostEqual(state(mn,en)[1]/mn,.05)
        self.assert_conservation(m,e,mn,en,d)

    def test_rain_refreezes_in_cold_pack(self):
        m,e=10.,-5*CI*10
        mn,en,d=advance(m,e,0.,0.,.2,0.,.05,100)
        self.assertAlmostEqual(d["refreeze"],.2)
        self.assertLess(state(mn,en)[2],0.)
        self.assertEqual(d["drain"],0.)
        self.assert_conservation(m,e,mn,en,d)

    def test_wet_evaporation_enthalpy(self):
        m,e=10.,.5*LF
        mn,en,d=advance(m,e,LV*.1/100,-.1,0.,0.,.05,100)
        self.assertAlmostEqual(state(mn,en)[1],.4)
        self.assertAlmostEqual(d["melt"],0.)
        self.assertAlmostEqual(d["refreeze"],0.)
        self.assert_conservation(m,e,mn,en,d)

    def test_depletion_and_invalid_inputs(self):
        for args in ((1.,LF,0.,0.,0.,0.,.05,100),(10.,0.,0.,0.,-.1,0.,.05,100),
                     (10.,0.,0.,0.,0.,0.,1.,100)):
            with self.assertRaises(ValueError):
                advance(*args)

    def test_dry_scenario_conservation(self):
        a={"shortwave_mean":0.,"sky":1.,"longwave_grid_mean":250.}
        w=[(-5.,-6.,800.,2.,2.)]*4
        d=simulate(a,w,[0.,0.,0.],25.,"dry",.05,300)
        self.assertAlmostEqual(d["mass_residual"],0.,places=10)
        self.assertAlmostEqual(d["energy_residual"],0.,places=6)
        self.assertEqual(d["final_liquid"],0.)
