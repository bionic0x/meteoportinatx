import math
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_h10_p61_wet_volume import advance, ICE_DENSITY
from geo05_snow_density_volume import dry_volume_step


class WetVolume(unittest.TestCase):
    def step(self, ice=100., liquid=0., depth=.4, **overrides):
        args = dict(natural=0., produced=0., rain=0., melt=0., refreeze=0.,
                    sublimation=0., drain=0., natural_density=150.,
                    produced_density=400., target_ice_density=550.,
                    compaction_h=.1, dt_h=1.)
        args.update(overrides)
        return advance(ice, liquid, depth, **args)

    def test_exact_dry_settlement_without_deposition(self):
        r = self.step()
        dry = dry_volume_step(100., .4, natural_rate=0., natural_density=150.,
                             produced_rate=0., produced_density=400.,
                             target_density=550., compaction_h=.1, dt_h=1.)
        self.assertAlmostEqual(r["depth_m"], dry["depth_m"], places=12)
        self.assertAlmostEqual(r["ice"], 100.)
        self.assertAlmostEqual(r["liquid"], 0.)

    def test_separate_natural_and_produced_deposition(self):
        r = self.step(natural=15., produced=20., compaction_h=0.)
        self.assertAlmostEqual(r["depth_m"], .55)
        self.assertAlmostEqual(r["swe_mm"], 135.)
        self.assertAlmostEqual(r["added_solid_bulk_depth_m"], .15)

    def test_mixed_phase_events_and_ledger(self):
        r = self.step(liquid=2., natural=3., produced=4., rain=5.,
                      melt=6., refreeze=4., sublimation=1., drain=3.)
        self.assertAlmostEqual(r["ice"], 104.)
        self.assertAlmostEqual(r["liquid"], 6.)
        self.assertAlmostEqual(r["swe_mm"], 110.)
        self.assertAlmostEqual(r["depth_m"] * r["bulk_density_kg_m3"], 110.)
        self.assertAlmostEqual(r["material_depth_m"] + r["air_depth_m"], r["depth_m"])
        self.assertAlmostEqual(r["mass_residual_kg_m2"], 0.)
        self.assertAlmostEqual(r["volume_residual_m"], 0.)
        self.assertIsNone(r["actual_depth_m"])

    def test_drainage_is_not_automatic_collapse(self):
        r = self.step(liquid=10., drain=8., compaction_h=0.)
        self.assertAlmostEqual(r["depth_m"], .4)
        self.assertAlmostEqual(r["swe_mm"], 102.)
        self.assertAlmostEqual(r["air_depth_m"], .4 - 100./917. - .002)

    def test_material_volume_stops_settlement(self):
        i, w = 50., 70.
        material = i/917. + w/1000.
        r = self.step(ice=i, liquid=w, depth=.2, target_ice_density=900.,
                      compaction_h=10., dt_h=24.)
        self.assertAlmostEqual(r["depth_m"], material, places=12)
        self.assertGreaterEqual(r["air_depth_m"], 0.)

    def test_no_forcing_semigroup(self):
        r = self.step(liquid=5., dt_h=2.)
        a = self.step(liquid=5.)
        b = self.step(ice=a["ice"], liquid=a["liquid"], depth=a["depth_m"])
        self.assertAlmostEqual(r["depth_m"], b["depth_m"], places=12)

    def test_unknown_overfilled_and_all_liquid(self):
        r = self.step(depth=100./917., rain=1.)
        self.assertEqual(r["status"], "UNKNOWN_PORE_CAPACITY_EXCEEDED")
        self.assertEqual(r["advanced_hours"], 0.)
        self.assertIsNone(r["depth_m"])
        r = self.step(melt=100.)
        self.assertEqual(r["status"], "UNKNOWN_NO_SOLID_FRAMEWORK")

    def test_no_expansion_if_target_below_initial_density(self):
        r = self.step(ice=100., depth=.2, target_ice_density=250.)
        self.assertAlmostEqual(r["depth_m"], .2)
        self.assertAlmostEqual(r["settlement_m"], 0.)

    def test_invalid_flux_and_initial_geometry(self):
        for args in (dict(melt=101.), dict(refreeze=1.), dict(drain=1.),
                     dict(sublimation=101.), dict(rain=-1.), dict(depth=.01),
                     dict(dt_h=float("nan"))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.step(**args)
