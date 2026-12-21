import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_refinement_aggregate import aggregate,comparison,complete_24h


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

    def test_duration_roundoff_only(self):
        for elapsed in (86400.,86400.00000000099,86399.999999999):
            self.assertTrue(complete_24h({"status":"COMPLETE","elapsed_seconds":elapsed}))
        for elapsed in (None,True,float("nan"),float("inf"),86399.999,86400.001):
            self.assertFalse(complete_24h({"status":"COMPLETE","elapsed_seconds":elapsed}))
        self.assertFalse(complete_24h({"status":"THERMAL_REJECTED","elapsed_seconds":86400.}))
        def row(elapsed,value):
            return {"status":"COMPLETE","elapsed_seconds":elapsed,"runoff_mm_by_domain":[0.,value],
                    "points":[{"utc":"2017-03-30T12:00:00+00:00","runoff_mm_by_domain":[0.,value]}]}
        r=comparison("x","y",{"x":row(86400.,1.540718757197506),
                              "y":row(86400.00000000099,1.616949824058796)})
        self.assertEqual(r["status"],"NOT_CONVERGED_OR_THRESHOLD_UNOBSERVED")

    def test_spatial_difference_fails_gate(self):
        def run(value):
            return {"status":"COMPLETE","elapsed_seconds":86400,"runoff_mm_by_domain":[0.,value],
                    "points":[{"utc":"2017-03-30T12:00:00+00:00","runoff_mm_by_domain":[0.,value]}]}
        result=comparison("x","y",{"x":run(1.116),"y":run(1.453)})
        self.assertEqual(result["status"],"NOT_CONVERGED_OR_THRESHOLD_UNOBSERVED")


if __name__=="__main__":
    unittest.main()
