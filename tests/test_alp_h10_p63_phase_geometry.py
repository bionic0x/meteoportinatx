import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p63_phase_geometry import step, replay


class PhaseGeometry(unittest.TestCase):
    def parameters(self):
        return dict(natural_density=150.,produced_density=400.,
                    vapor_ice_density=200.,target_ice_density=550.,compaction_h=0.)
    def row(self,**changes):
        return dict({"start_seconds":0,"end_seconds":120,
                     "ice_before":100.,"liquid_before":2.,"natural_ice":3.,
                     "produced_ice":4.,"produced_liquid":1.,"mix_refreeze":1.,
                     "vapor_ice":-.5,"vapor_liquid":-.25,"rain":2.,
                     "melt":2.,"refreeze":0.,"drain":1.,
                     "ice_after":105.5,"liquid_after":4.75,
                     "ice_residual":0.,"liquid_residual":0.},**changes)
    def test_mixed_ordered_phase_transfer(self):
        r=step(self.row(),.4,**self.parameters())
        self.assertAlmostEqual(r["ice"],105.5)
        self.assertAlmostEqual(r["liquid"],4.75)
        self.assertAlmostEqual(r["depth_m"],.43)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0.)
        self.assertAlmostEqual(r["volume_residual_m"],0.)
    def test_positive_vapor_solid_has_explicit_volume(self):
        x=self.row(vapor_ice=2.,vapor_liquid=.25,ice_after=108.,liquid_after=5.25)
        r=step(x,.4,**self.parameters())
        self.assertAlmostEqual(r["depth_m"],.44)
        self.assertAlmostEqual(r["added_solid_bulk_depth_m"],.04)
    def test_reject_bad_mass_or_order(self):
        for x in (self.row(ice_after=106.),
                  self.row(vapor_liquid=-3.,liquid_after=2.),
                  self.row(mix_refreeze=4.),
                  self.row(ice_residual=.01)):
            with self.subTest(x=x),self.assertRaises(ValueError):
                step(x,.4,**self.parameters())
    def test_overfilled_returns_unknown_without_advancing(self):
        x=self.row(ice_before=100.,liquid_before=0.,natural_ice=0.,
                   produced_ice=0.,produced_liquid=0.,mix_refreeze=0.,
                   vapor_ice=0.,vapor_liquid=0.,rain=10.,melt=0.,
                   refreeze=0.,drain=0.,ice_after=100.,liquid_after=10.)
        r=step(x,100./917.,**self.parameters())
        self.assertEqual(r["status"],"UNKNOWN_PORE_CAPACITY_EXCEEDED")
        self.assertEqual(r["advanced_seconds"],0)
        self.assertIsNone(r["depth_m"])
    def test_replay_partial_and_discontinuous(self):
        source={"phase_steps_schema":"h10-phase-steps/1","dt_seconds":120,
                "elapsed_seconds":120,"complete":False,"phase_steps":[self.row()]}
        r=replay(source,initial_depth=.4,**self.parameters())
        self.assertEqual(r["status"],"PARTIAL_SOURCE")
        self.assertIsNone(r["final_depth_m"])
        self.assertEqual(len(r["history"]),1)
        source["elapsed_seconds"]=240
        source["phase_steps"].append(self.row(start_seconds=120,end_seconds=240))
        with self.assertRaises(ValueError):
            replay(source,initial_depth=.4,**self.parameters())
    def test_complete_replay_preserves_constant_state(self):
        x={k:0. for k in ("natural_ice","produced_ice","produced_liquid",
                          "mix_refreeze","vapor_ice","vapor_liquid","rain",
                          "melt","refreeze","drain")}
        rows=[self.row(**x,start_seconds=i*300,end_seconds=(i+1)*300,
                       liquid_before=0.,ice_after=100.,liquid_after=0.)
              for i in range(864)]
        s={"phase_steps_schema":"h10-phase-steps/1","dt_seconds":300,
           "elapsed_seconds":259200,"complete":True,"phase_steps":rows}
        p=dict(self.parameters(),compaction_h=.05)
        r=replay(s,initial_depth=.4,**p)
        self.assertTrue(r["complete"])
        import math
        expected=100./550.+(.4-100./550.)*math.exp(-.05*72)
        self.assertAlmostEqual(r["final_depth_m"],expected,places=11)
        self.assertEqual(len(r["history"]),864)
