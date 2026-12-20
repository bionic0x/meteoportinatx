import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_stable_exchange import exchange
from geo05_grandvalira_turbulent_interval import turbulent

class StableExchange(unittest.TestCase):
    def x(self,t=-2.,ts=-5.,u=1.,cap=.2,floor=0.,coefficient=.002):
        return exchange(t,t-1.,800.,u,ts,coefficient,ri_cap=cap,wind_floor=floor)
    def test_exact_neutral(self):
        r=self.x(t=-5.,ts=-5.)
        h,_,m=turbulent(-5.,-6.,800.,1.,-5.,.002)
        self.assertEqual((r["factor"],r["sensible_w_m2"],r["vapor_mass_kg_m2_s"]),(1.,h,m))
    def test_strong_stable_is_explicitly_capped(self):
        r=self.x(u=.2)
        self.assertGreater(r["thermal_bulk_ri_proxy"],.2)
        self.assertEqual(r["ri_used"],.2)
        self.assertEqual(r["factor"],.25)
        self.assertTrue(r["stable_cap_applied"])
    def test_floor_used_in_both_exchange_and_ri(self):
        r=self.x(u=.2,floor=.5)
        s=self.x(u=.5)
        self.assertTrue(r["wind_floor_applied"])
        for k in ("effective_u2_ms","thermal_bulk_ri_proxy","sensible_w_m2","vapor_mass_kg_m2_s"):
            self.assertEqual(r[k],s[k])
    def test_calm_stable_has_zero_flux_without_floor(self):
        r=self.x(u=0.)
        self.assertIsNone(r["thermal_bulk_ri_proxy"])
        self.assertEqual(r["regime"],"CALM_STABLE_ASSUMPTION")
        self.assertEqual(r["sensible_w_m2"],0.)
        self.assertEqual(r["vapor_mass_kg_m2_s"],0.)
    def test_unstable_outside_is_not_neutral_fallback(self):
        for u,status in ((0.,"UNSUPPORTED_CALM_UNSTABLE"),(.2,"UNSUPPORTED_UNSTABLE_RI")):
            r=self.x(t=-10.,ts=-5.,u=u)
            self.assertEqual(r["status"],status)
            self.assertIsNone(r["sensible_w_m2"])
            self.assertIsNone(r["vapor_mass_kg_m2_s"])
    def test_stable_cap_continuous(self):
        # Solve the wind producing Ri=.2 for a chosen temperature gradient.
        u2=math.sqrt(9.80665*2*3/(271.15*.2))
        u=u2*math.log(10/.001)/math.log(2/.001)
        a,b=self.x(u=u*(1-1e-8)),self.x(u=u*(1+1e-8))
        self.assertLess(abs(a["factor"]-b["factor"]),1e-7)
    def test_bad_input_and_effective_coefficient(self):
        for cap,floor in ((.21,0.),(.2,.6)):
            with self.assertRaises(ValueError):
                self.x(cap=cap,floor=floor)
        with self.assertRaises(ValueError):
            self.x(u=-1.)
        # Weakly unstable enhancement would exceed the neutral kernel's cap.
        r=self.x(t=-5.5,ts=-5.,u=2.,coefficient=.02)
        self.assertEqual(r["status"],"UNSUPPORTED_EFFECTIVE_COEFFICIENT")
        self.assertIsNone(r["sensible_w_m2"])
