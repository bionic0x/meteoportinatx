import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_mass_packing_shadow as p


class PackingShadow(unittest.TestCase):
    def test_exact_conservation_envelope(self):
        r=p.feasible_bounds(list(range(1,52)),[0]*51)
        self.assertEqual(r["state"],"CONDITIONALLY_FEASIBLE")
        self.assertEqual(r["total_kg_m2"],[51,51])
        self.assertEqual(r["interval_bounds_kg_m2"],[[1,1]]*51)

    def test_small_negative_compatible_only_with_error(self):
        a=[1.,.99]+[1.1]*49
        self.assertEqual(p.feasible_bounds(a,[0]*51)["state"],"INFEASIBLE_WITHIN_PACKING_BOUNDS")
        r=p.feasible_bounds(a,[.01]*51)
        self.assertEqual(r["state"],"CONDITIONALLY_FEASIBLE")
        self.assertGreaterEqual(r["interval_bounds_kg_m2"][1][0],0)

    def test_missing_error_and_support(self):
        self.assertEqual(p.feasible_bounds([0]*51,[None]*51)["state"],"UNKNOWN")
        self.assertEqual(p.feasible_bounds([0]*50,[0]*50)["state"],"UNKNOWN")

    def test_slr_units_and_unknown(self):
        self.assertEqual(p.depth_scenarios(10)["5"],{"depth_cm":5,"density_kg_m3":200})
        self.assertEqual(p.depth_scenarios(10)["20"]["depth_cm"],20)
        self.assertIsNone(p.depth_scenarios(None))
        self.assertIsNone(p.depth_scenarios(-1))
        self.assertIsNone(p.depth_scenarios(True))
        self.assertEqual(p.depth_scenarios(0)["10"]["depth_cm"],0)
