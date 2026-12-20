import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_refinement_aggregate import aggregate,comparison


class RefinementAggregateTests(unittest.TestCase):
    def test_missing_is_not_success(self):
        with tempfile.TemporaryDirectory() as root:
            result=aggregate(Path(root))
            self.assertEqual(len(result["missing_scenarios"]),5)
            self.assertFalse(result["conditional_refinement_pass"])
            self.assertFalse(result["physical_validation"])
            self.assertEqual(result["refinement"][0]["status"],"UNKNOWN_MISSING_RECEIPT")

    def test_rejected_run_is_not_convergence(self):
        runs={"x":{"status":"COMPLETE","elapsed_seconds":86400},"y":{"status":"THERMAL_REJECTED","elapsed_seconds":10}}
        self.assertEqual(comparison("x","y",runs)["status"],"UNKNOWN_INCOMPLETE_TRAJECTORY")

    def test_spatial_difference_fails_gate(self):
        def run(value):
            return {"status":"COMPLETE","elapsed_seconds":86400,"runoff_mm_by_domain":[0.,value],
                    "points":[{"utc":"2017-03-30T12:00:00+00:00","runoff_mm_by_domain":[0.,value]}]}
        result=comparison("x","y",{"x":run(1.116),"y":run(1.453)})
        self.assertEqual(result["status"],"NOT_CONVERGED_OR_THRESHOLD_UNOBSERVED")


if __name__=="__main__":
    unittest.main()
