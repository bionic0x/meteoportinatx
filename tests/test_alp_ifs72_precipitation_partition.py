import importlib.util
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs72_precipitation_partition import bounds, ARTIFACT, PIN
from alp_radiation_preserve import ARTIFACTS, archive_path


class Pin(unittest.TestCase):
    def test_exact_pin(self):
        self.assertEqual(ARTIFACTS[ARTIFACT],PIN)
        self.assertEqual(archive_path(ARTIFACT,PIN[0],PIN[2]),
                         f"alp/runs/radiation/{PIN[0]}/{ARTIFACT}-{PIN[2]}.zip")


@unittest.skipUnless(importlib.util.find_spec("scipy"),"SciPy required in dedicated contract workflow")
class Partition(unittest.TestCase):
    def test_exact(self):
        r=bounds([{"tp":[0,0],"sf":[0,0]},{"tp":[2,0],"sf":[1,0]}])
        self.assertEqual(r["total_bounds_mm"]["non_snow"],[1,1])
        self.assertIsNone(r["scalar_partition"])
    def test_negative_difference_reconciled(self):
        r=bounds([{"tp":[0,0],"sf":[0,0]},{"tp":[0,0.2],"sf":[0.1,0]}])
        self.assertEqual(r["negative_raw_residual_count"],1)
        self.assertAlmostEqual(r["total_bounds_mm"]["non_snow"][0],0.)
        self.assertAlmostEqual(r["total_bounds_mm"]["non_snow"][1],0.1)
    def test_infeasible(self):
        with self.assertRaises(ValueError):
            bounds([{"tp":[0,0],"sf":[0,0]},{"tp":[0,0],"sf":[1,0]}])
    def test_nonmonotonic(self):
        with self.assertRaises(ValueError):
            bounds([{"tp":[0,0],"sf":[0,0]},{"tp":[2,0],"sf":[1,0]},
                    {"tp":[1,0],"sf":[1,0]}])
    def test_nonzero_initial(self):
        with self.assertRaises(ValueError):
            bounds([{"tp":[1,0],"sf":[0,0]},{"tp":[2,0],"sf":[1,0]}])
