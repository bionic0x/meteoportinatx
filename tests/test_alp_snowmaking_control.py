import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_resource_constraints import Reservoir, Circuit, Request
from alp_snowmaking_control import Sector, control


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.r = Reservoir(1000, 1000, 0, 0, 1000)
        self.c = Circuit("c", 100, 100, .8, 100)
        self.q = Request("a", "c", 100, 1, 20, .8, 1)
        self.s = Sector("a", 1000, 20, 30, 400, 0, 2, False, self.q)

    def run_control(self, sector=None, power=1000, **kw):
        return control(self.r, [self.c], [sector or self.s], power, **kw)

    def test_target_stop(self):
        d = self.run_control(replace(self.s, depth_cm=30))
        self.assertEqual(d["withdrawal_m3"], 0)
        self.assertEqual(d["decisions"]["a"]["reason"], "TARGET_REACHED")

    def test_exact_target(self):
        d = self.run_control()
        self.assertAlmostEqual(d["withdrawal_m3"], 50)
        self.assertAlmostEqual(d["decisions"]["a"]["depth_after_deposition_cm"], 30)

    def test_anticipatory_loss(self):
        d = self.run_control(replace(self.s, depth_cm=30, forecast_loss_cm=5))
        self.assertAlmostEqual(d["decisions"]["a"]["projected_depth_cm"], 30)

    def test_hysteresis(self):
        s = replace(self.s, depth_cm=29)
        self.assertEqual(self.run_control(s)["withdrawal_m3"], 0)
        self.assertGreater(self.run_control(replace(s, was_running=True))["withdrawal_m3"], 0)

    def test_minimum_flow(self):
        s = replace(self.s, depth_cm=29.99, was_running=True)
        self.assertEqual(self.run_control(s)["withdrawal_m3"], 0)

    def test_weather_stop(self):
        s = replace(self.s, machine=replace(self.q, max_flow_m3h=0, min_flow_m3h=0))
        self.assertEqual(self.run_control(s)["withdrawal_m3"], 0)

    def test_resource_limit(self):
        d = self.run_control(power=25)
        self.assertEqual(d["decisions"]["a"]["reason"], "RESOURCE_LIMIT")
        self.assertLess(d["decisions"]["a"]["projected_depth_cm"], 30)

    def test_cost(self):
        d = self.run_control(price_eur_kwh=.2)
        self.assertAlmostEqual(d["decisions"]["a"]["energy_cost_eur"], d["energy_kwh"]*.2)

    def test_missing_loss(self):
        with self.assertRaises(ValueError):
            self.run_control(replace(self.s, forecast_loss_cm=None))

    def test_water_budget(self):
        r = replace(self.r, storage_m3=30, reserve_m3=20)
        d = control(r, [self.c], [self.s], 1000)
        self.assertAlmostEqual(d["withdrawal_m3"], 10)
        self.assertAlmostEqual(d["storage_end_m3"], 20)
