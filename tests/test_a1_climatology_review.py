"""Synthetic review guardrails; no network or publication."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_climatology_review as r  # noqa: E402


def sample(n=8):
    source={name:{"status":"CAPTURED","source_sha256":"a"*64,"expected_geo07_sha256":"a"*64,
                  "matches_geo07":True,"selected_rows":100,"subset_sha256":"b"*64} for name in r.clim.FILES}
    source[r.clim.FILES[0]].update(source_sha256="c"*64,matches_geo07=False)
    years={str(y):{"n":25 if i<n else 0,"expected":31,"qualified":i<n} for i,y in enumerate(r.clim.YEARS)}
    return {"kind":r.clim.KIND,"operational_reference":False,"bins":[{"station_id":"mf-test",
            "variable":"temperature_c","label_month":1,"label_hour_utc":0,"yearly":years,"qualified_years":n}]},{"sources":source}


class Review(unittest.TestCase):
    def test_stricter_coverage_does_not_authorize(self):
        a,b=sample()
        out=r.evaluate(a,b)
        self.assertEqual(out["coverage"]["at_least_8_years"],1)
        self.assertEqual(out["coverage"]["all_10_years"],0)
        self.assertEqual(out["status"],"BLOCKED_SOURCE_VERSION")
        self.assertEqual(out["approved_bins"],0)
        self.assertFalse(out["operational_reference"])

    def test_five_is_not_eight(self):
        a,b=sample(5)
        out=r.evaluate(a,b)
        self.assertEqual(out["coverage"]["at_least_5_years"],1)
        self.assertEqual(out["coverage"]["at_least_8_years"],0)

    def test_inconsistent_denominator_rejected(self):
        a,b=sample()
        a["bins"][0]["yearly"]["2015"]["qualified"]=False
        with self.assertRaises(ValueError):
            r.evaluate(a,b)


if __name__=="__main__":
    unittest.main()
