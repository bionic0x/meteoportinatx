import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from geo_obs_wfj_regime_eligibility import eligibility, score


class RegimeEligibilityTests(unittest.TestCase):
    def fixture(self):
        return {"schema":"wfj-regime-input/1","origin":"FROZEN_MODEL_DIAGNOSTICS",
                "state_sha256":"a"*64,"forcing_sha256":"b"*64,
                "issued_utc":"2026-12-19T00:00:00Z","frozen_utc":"2026-12-19T01:00:00Z",
                "valid_start_utc":"2026-12-19T02:00:00Z","valid_end_utc":"2026-12-19T03:00:00Z",
                "snow_present":True,"bulk_state_valid":True,"layer_state_valid":True,
                "forcing_complete":True,"initial_liquid_mm":0.,"precipitation_regime":"NONE",
                "melt_risk":"NO","prior_tss":{"observed_utc":"2026-12-19T00:30:00Z",
                "retrieved_utc":"2026-12-19T00:40:00Z","temperature_c":-2.},
                "persistence_max_age_seconds":7200}

    def test_candidates_not_preference(self):
        row=self.fixture()
        old=copy.deepcopy(row)
        r=eligibility(row)
        self.assertEqual(r["conditional_candidates"],["H10","H11"])
        self.assertIsNone(r["selected_model"])
        self.assertTrue(r["persistence_baseline_available"])
        self.assertFalse(r["operational"])
        self.assertEqual(row,old)
        for change in ({"initial_liquid_mm":.1},{"melt_risk":"POSSIBLE"},
                       {"precipitation_regime":"SOLID"}):
            self.assertEqual(eligibility(dict(row,**change))["conditional_candidates"],["H11"])

    def test_fail_closed(self):
        row=self.fixture()
        for change in ({"forcing_complete":False},{"initial_liquid_mm":None},
                       {"melt_risk":"UNKNOWN"},{"precipitation_regime":"UNKNOWN"},
                       {"snow_present":False}):
            self.assertEqual(eligibility(dict(row,**change))["conditional_candidates"],[])
        for change in ({"forcing_complete":1},{"initial_liquid_mm":True},
                       {"frozen_utc":"2026-12-20T01:00:00Z"},{"origin":"OBSERVED_FUTURE"}):
            with self.assertRaises(ValueError):
                eligibility(dict(row,**change))
        row["prior_tss"]["retrieved_utc"]="2026-12-19T02:00:00Z"
        with self.assertRaises(ValueError):
            eligibility(row)

    def test_common_support_and_missing(self):
        p={"utc":"2017-03-30T12:00:00Z","obs_tss_c":0.,"h11_c":-1.,"h10_c":2.,"persistence_c":0.}
        q=dict(p,utc="2017-03-30T12:30:00Z",h10_c=None)
        r=score([p,q])
        self.assertEqual(r["scores"]["h11_c"]["mae"],1.)
        self.assertEqual(r["scores"]["h11_c"]["n"],1)
        self.assertEqual(r["availability_counts"]["h11_c"],2)
        self.assertIsNone(score([q])["scores"]["h11_c"]["mae"])
        with self.assertRaises(ValueError):
            score([p,p])


if __name__=="__main__":
    unittest.main()
