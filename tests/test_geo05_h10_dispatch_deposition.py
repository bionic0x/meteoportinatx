import copy
import sys
import unittest
from math import fsum
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_h10_dispatch_deposition import deposition_schedule, substep_input
from geo05_h10_native_wetbulb_gate import replay
from geo05_wet_produced_input import deposit, CI, LF


class DispatchDeposition(unittest.TestCase):
    def fixture(self):
        a=(-5.,-5.,800.,0.,0.)
        return replay({0:a,3:a},-2.,6.)

    def test_native_dispatch_to_areal_mass(self):
        d=deposition_schedule(self.fixture(),area_m2=1000.,liquid_fraction=.15)
        self.assertAlmostEqual(d["totals"]["deposited_kg"],21000.)
        self.assertAlmostEqual(d["totals"]["produced_mass_kg_m2"],21.)
        self.assertEqual(d["weather_unknown_hours"],69)
        for dt in (120,300):
            v=fsum(substep_input(d,start_seconds=t,dt_seconds=dt)["produced_mass"]
                   for t in range(0,72*3600,dt))
            self.assertAlmostEqual(v,21.)
        x=substep_input(d,start_seconds=0,dt_seconds=300)
        m,e,ledger=deposit(100.,-500*CI,natural_mass=0.,natural_temp=0.,**x)
        self.assertAlmostEqual(m,100.+x["produced_mass"])
        self.assertAlmostEqual(ledger["produced_enthalpy"],LF*x["produced_mass"]*.15)

    def test_reject_bad_area_and_phase(self):
        for a,f,t in ((0.,.1,0.),(1000.,1.,0.),(1000.,.1,-2.),(float("nan"),.1,0.)):
            with self.assertRaises(ValueError):
                deposition_schedule(self.fixture(),area_m2=a,liquid_fraction=f,temperature_c=t)

    def test_reject_bad_ledger(self):
        d=self.fixture()
        for key,value in (("loss_kg",1.),("start_h",2),("status","UNKNOWN")):
            x=copy.deepcopy(d)
            x["hours"][0][key]=value
            with self.assertRaises((ValueError,ArithmeticError)):
                deposition_schedule(x,area_m2=1000.,liquid_fraction=0.)
        x=copy.deepcopy(d)
        x["totals"]["deposited_kg"]+=1
        with self.assertRaises(ArithmeticError):
            deposition_schedule(x,area_m2=1000.,liquid_fraction=0.)

    def test_reject_bad_substep(self):
        d=deposition_schedule(self.fixture(),area_m2=1000.,liquid_fraction=0.)
        for t,dt in ((-120,120),(3590,120),(0,600),(72*3600,120)):
            with self.assertRaises(ValueError):
                substep_input(d,start_seconds=t,dt_seconds=dt)

    def test_exact_hourly_transfer_and_policy_block(self):
        d=deposition_schedule(self.fixture(),area_m2=2000.,liquid_fraction=.15)
        for dt in (120,300):
            for h,row in enumerate(d["hours"]):
                steps=[substep_input(d,start_seconds=t,dt_seconds=dt)
                       for t in range(h*3600,(h+1)*3600,dt)]
                self.assertAlmostEqual(fsum(s["produced_mass"] for s in steps),
                                       row["deposited_kg"]/2000.)
                self.assertAlmostEqual(fsum(LF*s["produced_mass"]*s["produced_liquid_fraction"]
                                           for s in steps),
                                       LF*row["deposited_kg"]*.15/2000.)
                if row["gate_status"]=="UNKNOWN":
                    self.assertTrue(all(s["produced_mass"]==0 for s in steps))
        self.assertAlmostEqual(d["totals"]["produced_mass_kg_m2"],10.5)

    def test_reject_consistent_gate_bypass_even_with_closed_mass(self):
        for status,eligible in (("UNKNOWN",None),("WARM",False),("WIND",False),
                                ("WARM_AND_WIND",False)):
            x=self.fixture()
            x["hours"][0].update(status=status,sampled_eligible=eligible)
            with self.assertRaisesRegex(ArithmeticError,"bypasses weather gate"):
                deposition_schedule(x,area_m2=1000.,liquid_fraction=0.)
