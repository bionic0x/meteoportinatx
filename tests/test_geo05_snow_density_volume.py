import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_snow_density_volume import dry_volume_step,diagnostic,replay


def args(**extra):
    return dict(natural_rate=1.,natural_density=100.,produced_rate=2.,
                produced_density=400.,target_density=550.,compaction_h=0.,dt_h=3.,**{})|extra


class DryVolumeTests(unittest.TestCase):
    def test_exact_additive_volume(self):
        d=dry_volume_step(25.,.125,**args())
        self.assertAlmostEqual(d["swe_mm"],34.)
        self.assertAlmostEqual(d["depth_m"],.17)
        self.assertAlmostEqual(d["density_kg_m3"],200.)
        self.assertEqual(d["settlement_m"],0.)

    def test_exact_settlement_no_input(self):
        d=dry_volume_step(25.,.125,**args(natural_rate=0.,produced_rate=0.,compaction_h=.1))
        expected=25/550+(.125-25/550)*math.exp(-.3)
        self.assertAlmostEqual(d["depth_m"],expected)
        self.assertEqual(d["swe_mm"],25.)
        self.assertGreater(d["density_kg_m3"],200.)

    def test_constant_forcing_semigroup(self):
        a=dry_volume_step(25.,.125,**args(compaction_h=.1))
        b=dry_volume_step(25.,.125,**args(compaction_h=.1,dt_h=1.))
        c=dry_volume_step(b["swe_mm"],b["depth_m"],**args(compaction_h=.1,dt_h=2.))
        self.assertAlmostEqual(a["depth_m"],c["depth_m"],places=12)
        self.assertAlmostEqual(a["swe_mm"],c["swe_mm"],places=12)

    def test_wet_or_missing_gate(self):
        q=dict(liquid_mass=0.,melt=0.,refreeze=0.,drain=0.,rain=0.,vapor=0.)
        self.assertEqual(diagnostic(25.,.125,**q,**args())["status"],"CONDITIONAL_DRY")
        for key in q:
            self.assertIsNone(diagnostic(25.,.125,**(q|{key:.01}),**args())["depth_m"])
        self.assertEqual(diagnostic(25.,.125,**(q|{"liquid_mass":None}),**args())["status"],"UNKNOWN_FORCING")

    def test_invalid_inputs(self):
        for change in ({"natural_density":0.},{"produced_density":600.},{"target_density":100.},
                       {"compaction_h":-1.},{"dt_h":0.},{"natural_rate":None}):
            with self.assertRaises(ValueError):
                dry_volume_step(25.,.125,**args(**change))

    def test_replay(self):
        d=replay()
        self.assertEqual(len(d["scenarios"]),18)
        self.assertFalse(d["operational"])
        self.assertLess(d["checks"]["mass"],1e-8)
        self.assertLess(d["checks"]["volume"],1e-10)
        self.assertLess(d["checks"]["depth_step_difference_m"],1e-10)
