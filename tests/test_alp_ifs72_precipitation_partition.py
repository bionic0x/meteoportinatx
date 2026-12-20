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

    def test_joint_witnesses(self):
        rows=[{"tp":[0,0],"sf":[0,0]},
              {"tp":[0.8,0.3],"sf":[0.9,0.2]},
              {"tp":[2,0.2],"sf":[1.5,0.1]},
              {"tp":[2.1,0.3],"sf":[1.8,0.2]}]
        r=bounds(rows)
        w={x["name"]:x for x in r["joint_witnesses"]}
        self.assertEqual(len(w),9)
        self.assertIsNone(r["scalar_partition"])
        for x in w.values():
            self.assertEqual(len(x["intervals"]),3)
            self.assertLessEqual(x["max_cumulative_violation_mm"],1e-8)
            self.assertLessEqual(x["mass_closure_error_mm"],1e-8)
            s=p=0.
            for j,i in enumerate(x["intervals"],1):
                self.assertGreaterEqual(i["snow_mm"],0)
                self.assertGreaterEqual(i["non_snow_mm"],0)
                self.assertAlmostEqual(i["total_mm"],i["snow_mm"]+i["non_snow_mm"])
                s+=i["snow_mm"]
                p+=i["total_mm"]
                for key,val in (("sf",s),("tp",p)):
                    v,e=rows[j][key]
                    self.assertLessEqual(abs(val-v),e+1e-8)
            self.assertAlmostEqual(s,x["totals_mm"]["snow"])
            self.assertAlmostEqual(p,x["totals_mm"]["total"])
        for key in ("snow","non_snow","total"):
            for direction,k in (("min",0),("max",1)):
                self.assertAlmostEqual(w[direction+"_"+key]["totals_mm"][key],
                                       r["total_bounds_mm"][key][k])
        self.assertGreaterEqual(w["reference_l1"]["objective_value"],0)

    def test_joint_exact_reference_zero(self):
        r=bounds([{"tp":[0,0],"sf":[0,0]},{"tp":[2,0],"sf":[1,0]},
                  {"tp":[3,0],"sf":[2,0]}])
        for x in r["joint_witnesses"]:
            self.assertEqual(x["totals_mm"],{"snow":2.,"non_snow":1.,"total":3.})
        reference=next(x for x in r["joint_witnesses"] if x["name"]=="reference_l1")
        self.assertAlmostEqual(reference["objective_value"],0.)
