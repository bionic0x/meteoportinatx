import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_resource_constraints import Reservoir, Circuit, Request, dispatch, pump_kwh_m3


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.r = Reservoir(100, 120, 20, 0, 100)
        self.c = Circuit("c", 100, 367.098, 1, 100)
        self.q = Request("a", "c", 100, 0, 20, .8, 1)

    def test_pump_formula(self):
        self.assertAlmostEqual(pump_kwh_m3(360, .8), 1.22583125)

    def test_storage_and_mass(self):
        d = dispatch(self.r, [self.c], [self.q], 1000)
        self.assertAlmostEqual(d["withdrawal_m3"], 80)
        self.assertAlmostEqual(d["storage_end_m3"], 20)
        a = d["allocations"][0]
        self.assertAlmostEqual(a["retained_kg"]+a["loss_kg"], 80000)

    def test_zero_flow(self):
        c = Circuit("c", 0, 100, .8, 100)
        d = dispatch(self.r, [c], [self.q], 100)
        self.assertEqual(d["withdrawal_m3"], 0)
        self.assertEqual(d["energy_kwh"], 0)

    def test_power_and_priority(self):
        b = Request("b", "c", 100, 0, 20, .8, 2)
        d = dispatch(self.r, [self.c], [b, self.q], 30)
        self.assertEqual(d["allocations"][0]["id"], "a")
        self.assertLessEqual(d["energy_kwh"], 30+1e-8)
        self.assertEqual(d["allocations"][1]["flow_m3h"], 0)

    def test_minimum_flow(self):
        q = Request("a", "c", 100, 20, 20, .8, 1)
        self.assertEqual(dispatch(self.r, [self.c], [q], 25)["withdrawal_m3"], 0)

    def test_spill(self):
        r = Reservoir(100, 120, 20, 50, 0)
        d = dispatch(r, [self.c], [], 100)
        self.assertEqual(d["spill_m3"], 30)
        self.assertEqual(d["storage_end_m3"], 120)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            dispatch(self.r, [self.c], [self.q], None)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            dispatch(self.r, [self.c], [self.q, self.q], 100)

    def test_pump_cap(self):
        c = Circuit("c", 100, 367.098, 1, 5)
        d = dispatch(self.r, [c], [self.q], 100)
        self.assertLessEqual(d["allocations"][0]["pump_kw"], 5+1e-8)

    def test_shared_site(self):
        c = Circuit("d", 100, 367.098, 1, 100)
        b = Request("b", "d", 100, 0, 20, .8, 2)
        d = dispatch(self.r, [self.c,c], [self.q,b], 50)
        self.assertLessEqual(d["energy_kwh"], 50+1e-8)
