"""Synthetic coupling tests; real meteorological replay is a separate gate."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_precipitation_snow import simulate
from geo05_h10_native_wetbulb_gate import replay
from geo05_grandvalira_liquid_retention import CI, LF


class ProducedCoupling(unittest.TestCase):
    def forcing(self):
        a=(-5.,-5.,800.,0.,0.)
        rad=[(0.,250.)]*24
        atm={h:a for h in range(0,73,3)}
        precip=[{"start_h":i*3,"end_h":(i+1)*3,"snow_mm":.25,
                 "non_snow_mm":.05} for i in range(24)]
        return rad,atm,precip,replay({0:a,3:a},-2.,6.)

    def test_wet_and_dry_transfer(self):
        rad,atm,p,d=self.forcing()
        for dt in (120,300):
            for f,t in ((.15,0.),(0.,-5.)):
                v=simulate(rad,atm,p,mode="assume_liquid_at_0c",dt=dt,
                           produced_dispatch=d,produced_area_m2=10000.,
                           produced_liquid_fraction=f,produced_temperature_c=t)
                self.assertTrue(v["complete"])
                l=v["totals"]
                self.assertAlmostEqual(l["natural_mass"],6.)
                self.assertAlmostEqual(l["produced_mass"],2.1)
                self.assertAlmostEqual(l["produced_liquid_input"],2.1*f)
                self.assertAlmostEqual(l["produced_ice_input"],2.1*(1-f))
                self.assertAlmostEqual(l["produced_enthalpy"],2.1*((1-f)*CI*t+f*LF))
                self.assertLessEqual(abs(v["mass_residual_kg_m2"]),1e-7)
                self.assertLessEqual(abs(v["energy_residual_j_m2"]),1e-4)
                self.assertLessEqual(abs(v["produced_transfer_residual_mm"]),1e-8)
                self.assertLessEqual(abs(v["produced_enthalpy_transfer_residual_j_m2"]),1e-4)

    def test_zero_schedule_preserves_physical_result(self):
        rad,atm,p,d=self.forcing()
        base=simulate(rad,atm,p,mode="omit_non_snow",dt=300)
        zero=simulate(rad,atm,p,mode="omit_non_snow",dt=300,
                      produced_dispatch=replay({},-2.,6.),produced_area_m2=10000.,
                      produced_liquid_fraction=.15)
        self.assertEqual(base["snapshots"],zero["snapshots"])
        self.assertEqual(base["totals"],zero["totals"])
        self.assertEqual(zero["produced_deposition"]["weather_unknown_hours"],72)

    def test_partial_run_consumes_only_supported_deposition(self):
        rad,atm,p,d=self.forcing()
        a=atm[0]
        dispatch=replay({0:a,3:a,6:a},-2.,6.)
        del atm[6]
        v=simulate(rad,atm,p,mode="omit_non_snow",dt=120,
                   produced_dispatch=dispatch,produced_area_m2=10000.,
                   produced_liquid_fraction=.15)
        self.assertFalse(v["complete"])
        self.assertEqual(v["elapsed_seconds"],10800)
        self.assertAlmostEqual(v["totals"]["produced_mass"],2.1)
        self.assertGreater(v["produced_deposition"]["scheduled_mass_kg_m2"],2.1)
        self.assertAlmostEqual(v["produced_transfer_residual_mm"],0.)

    def test_invalid_or_unbound_deposition_rejected(self):
        rad,atm,p,d=self.forcing()
        for kw in (dict(produced_area_m2=10000.),
                   dict(produced_dispatch=d,produced_area_m2=0.,produced_liquid_fraction=.15),
                   dict(produced_dispatch=d,produced_area_m2=10000.,produced_liquid_fraction=.15,
                        produced_temperature_c=-2.)):
            with self.assertRaises(ValueError):
                simulate(rad,atm,p,mode="omit_non_snow",dt=300,**kw)
