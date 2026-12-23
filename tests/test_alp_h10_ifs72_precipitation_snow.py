import importlib.util
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_precipitation_snow import witnesses, simulate, acceptance
from alp_h10_ifs72_wet_replay import simulate as baseline


class SnowCoupling(unittest.TestCase):
    def forcing(self):
        return [(0.,250.)]*24,{h:(-3.,-4.,800.,3.,4.) for h in range(0,73,3)}
    def intervals(self,snow=0.,other=0.):
        return [{"start_h":3*i,"end_h":3*(i+1),"snow_mm":snow,"non_snow_mm":other} for i in range(24)]
    def test_zero_matches_previous_wet_replay(self):
        r,a=self.forcing()
        x=simulate(r,a,self.intervals(),mode="omit_non_snow",dt=300)
        b=baseline(r,a,swe=100.,t0=-5.,albedo=.8,cap=.02,coefficient=.002,dt=300)
        self.assertTrue(x["complete"])
        self.assertAlmostEqual(x["snapshots"][-1]["swe"],b["snapshots"][-1]["swe"],places=9)
        self.assertAlmostEqual(x["snapshots"][-1]["bulk_temp_c"],b["snapshots"][-1]["bulk_temp_c"],places=9)
    def test_mass_and_enthalpy(self):
        r,a=self.forcing()
        for mode in ("omit_non_snow","assume_liquid_at_0c"):
            v=simulate(r,a,self.intervals(.25,.05),mode=mode,dt=120)
            self.assertTrue(v["complete"])
            self.assertAlmostEqual(v["totals"]["natural_mass"],6.)
            self.assertAlmostEqual(v["totals"]["rain"]+v["omitted_non_snow_mm"],1.2)
            self.assertAlmostEqual(v["mass_residual_kg_m2"],0.)
            self.assertAlmostEqual(v["energy_residual_j_m2"],0.,places=4)
    def test_snow_temperature_hypothesis_preserves_default_and_mass(self):
        r,a=self.forcing()
        args=(r,a,self.intervals(.25,.05))
        kw=dict(mode="assume_liquid_at_0c",dt=300,cap=.05)
        implicit=simulate(*args,**kw)
        explicit=simulate(*args,**kw,snow_temperature_mode="AIR_CAPPED")
        zero=simulate(*args,**kw,snow_temperature_mode="ZERO_C")
        self.assertEqual(implicit,explicit)
        self.assertTrue(zero["complete"])
        self.assertAlmostEqual(zero["totals"]["natural_mass"],6.)
        self.assertAlmostEqual(zero["totals"]["natural_enthalpy"],0.)
        self.assertLess(explicit["totals"]["natural_enthalpy"],0.)
        self.assertLess(abs(zero["mass_residual_kg_m2"]),1e-8)
        self.assertLess(abs(zero["energy_residual_j_m2"]),1e-4)
        with self.assertRaises(ValueError):
            simulate(*args,**kw,snow_temperature_mode="UNKNOWN")
    def test_precipitation_swe_sensitivity_plus_minus_20_percent(self):
        # Frozen synthetic cold case; same initial pack, forcing, phase and timestep.
        # Test mass transfer and closure in H10, not calibrated predictive skill.
        r,a=self.forcing()
        for dt in (300,120):
            for mode in ("omit_non_snow","assume_liquid_at_0c"):
                results=[]
                for factor in (.8,1.,1.2):
                    with self.subTest(dt=dt,mode=mode,factor=factor):
                        v=simulate(r,a,self.intervals(.25*factor,.05*factor),
                                   mode=mode,dt=dt)
                        self.assertTrue(v["complete"])
                        self.assertEqual(v["elapsed_seconds"],72*3600)
                        self.assertAlmostEqual(v["totals"]["natural_mass"],6.*factor,places=8)
                        self.assertAlmostEqual(v["totals"]["rain"]+v["omitted_non_snow_mm"],
                                               1.2*factor,places=8)
                        self.assertLess(abs(v["mass_residual_kg_m2"]),1e-7)
                        self.assertLess(abs(v["energy_residual_j_m2"]),1e-4)
                        self.assertLess(abs(v["snow_transfer_residual_mm"]),1e-8)
                        self.assertLess(abs(v["non_snow_transfer_residual_mm"]),1e-8)
                        results.append(v["snapshots"][-1]["swe"])
                # Only this cold, fixed-forcing fixture: no global monotonicity claim.
                self.assertEqual(len(results),3)
                self.assertLess(results[0],results[1])
                self.assertLess(results[1],results[2])

    def test_negative_rejected(self):
        r,a=self.forcing()
        with self.assertRaises(ValueError):
            simulate(r,a,self.intervals(-.1),mode="omit_non_snow",dt=300)
    def test_missing_stops_without_partial_deposition(self):
        r,a=self.forcing()
        del a[3]
        v=simulate(r,a,self.intervals(.25,.05),mode="omit_non_snow",dt=300)
        self.assertEqual(v["elapsed_seconds"],0)
        self.assertEqual(v["totals"]["natural_mass"],0.)
    @unittest.skipUnless(importlib.util.find_spec("scipy"),"SciPy required in dedicated CI")
    def test_nine_feasible_witnesses(self):
        rows=[{"tp":[0,0],"sf":[0,0]},{"tp":[.1,.1],"sf":[.15,.01]},
              {"tp":[1,.1],"sf":[.5,.01]}]
        out=witnesses(rows)
        self.assertEqual(len(out),9)
        for v in out.values():
            self.assertLessEqual(v["max_cumulative_violation_mm"],1e-8)
            self.assertEqual(len(v["intervals"]),2)
    @unittest.skipUnless(importlib.util.find_spec("scipy"),"SciPy required in dedicated CI")
    def test_infeasible_rejected(self):
        with self.assertRaises(ValueError):
            witnesses([{"tp":[0,0],"sf":[0,0]},{"tp":[0,0],"sf":[1,0]}])

    def test_execution_acceptance(self):
        names=[str(i) for i in range(9)]
        base={"complete":True,"elapsed_seconds":72*3600,"termination":"COMPLETE"}
        runs=[dict(base,trajectory=n,mode=m,dt_seconds=d) for n in names
              for m in ("omit_non_snow","assume_liquid_at_0c") for d in (300,120)]
        controls=[dict(base,dt_seconds=d) for d in (300,120)]
        self.assertEqual(acceptance(runs,controls,names)["status"],"PASS")
        controls[0]["complete"]=False
        self.assertEqual(acceptance(runs,controls,names)["status"],"INCOMPLETE")
        with self.assertRaises(ArithmeticError):
            acceptance(runs[:-1]+[runs[0]],controls,names)

    def test_partial_transfer_accounting(self):
        r,a=self.forcing()
        del a[6]
        for mode in ("omit_non_snow","assume_liquid_at_0c"):
            v=simulate(r,a,self.intervals(.25,.05),mode=mode,dt=120)
            self.assertFalse(v["complete"])
            self.assertEqual(v["elapsed_seconds"],10800)
            self.assertAlmostEqual(v["totals"]["natural_mass"],.25)
            self.assertAlmostEqual(v["totals"]["rain"]+v["omitted_non_snow_mm"],.05)
            self.assertAlmostEqual(v["snow_transfer_residual_mm"],0.)
            self.assertAlmostEqual(v["non_snow_transfer_residual_mm"],0.)


    def test_phase_trace_opt_in_equivalent_and_complete(self):
        r,a=self.forcing()
        args=(r,a,self.intervals(.25,.05))
        kw=dict(mode="assume_liquid_at_0c",dt=300,cap=.05)
        reference=simulate(*args,**kw)
        trace=simulate(*args,**kw,record_phase_steps=True)
        self.assertTrue(trace["complete"])
        self.assertEqual(trace.pop("phase_steps_schema"),"h10-phase-steps/1")
        rows=trace.pop("phase_steps")
        self.assertEqual(reference,trace)
        self.assertEqual(len(rows),864)
        self.assertAlmostEqual(sum(x["natural_ice"] for x in rows),6.)
        self.assertAlmostEqual(sum(x["rain"] for x in rows),1.2)
        self.assertAlmostEqual(sum(x["vapor_ice"]+x["vapor_liquid"] for x in rows),
                               reference["totals"]["vapor"])
        self.assertAlmostEqual(sum(x["refreeze"]+x["mix_refreeze"] for x in rows),
                               reference["totals"]["refreeze"])
        for i,x in enumerate(rows):
            self.assertEqual((x["start_seconds"],x["end_seconds"]),(i*300,(i+1)*300))
            self.assertLessEqual(abs(x["ice_residual"]),1e-8)
            self.assertLessEqual(abs(x["liquid_residual"]),1e-8)
            if i:
                self.assertEqual(x["ice_before"],rows[i-1]["ice_after"])
                self.assertEqual(x["liquid_before"],rows[i-1]["liquid_after"])
        self.assertEqual(rows[-1]["ice_after"],reference["snapshots"][-1]["ice"])
        self.assertEqual(rows[-1]["liquid_after"],reference["snapshots"][-1]["liquid"])

    def test_phase_trace_partial_and_disabled(self):
        r,a=self.forcing()
        del a[6]
        args=(r,a,self.intervals(.25,.05))
        kw=dict(mode="omit_non_snow",dt=120)
        out=simulate(*args,**kw,record_phase_steps=True)
        self.assertFalse(out["complete"])
        self.assertEqual(out["elapsed_seconds"],10800)
        self.assertEqual(len(out["phase_steps"]),90)
        self.assertEqual(out["phase_steps"][-1]["end_seconds"],10800)
        self.assertNotIn("phase_steps",simulate(*args,**kw))
        with self.assertRaises(ValueError):
            simulate(*args,**kw,record_phase_steps=1)

    def test_phase_trace_wet_and_dry_vapor_partitions(self):
        # Warm, humid atmosphere and liquid input at 0 C; only one complete
        # 3 h interval is supported, so no extrapolation of forcing.
        r=[(0.,315.)]*24
        a={0:(1.,.5,800.,3.,4.),3:(1.,.5,800.,3.,4.)}
        out=simulate(r,a,self.intervals(0.,.5),mode="assume_liquid_at_0c",
                     dt=120,t0=0.,cap=.05,record_phase_steps=True)
        rows=out["phase_steps"]
        self.assertEqual(len(rows),90)
        self.assertTrue(any(x["liquid_after"]>0 for x in rows))
        self.assertTrue(any(x["vapor_liquid"]>0 for x in rows))
        self.assertTrue(any(x["vapor_ice"]>0 for x in rows))
        self.assertLessEqual(max(abs(x["liquid_residual"]) for x in rows),1e-8)
