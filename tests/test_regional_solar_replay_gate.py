"""Fixed-denominator solar replay acceptance, not observational skill."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import regional_grid_solar_replay as replay


class SolarReplayGate(unittest.TestCase):
    def fixture(self):
        return {"period":["2026-12-20T00:00:00+00:00","2026-12-23T00:00:00+00:00"],
                "sites":{name:{"state":"COMPLETE","revised_complete_members":51,
                               "valid_hours":3672,"expected_hours":3672,
                               "revised_rejection_hours":{}}
                         for name in replay.EXPECTED_SITES}}

    def test_exact_four_sites_and_14688_member_hours(self):
        result=replay.acceptance(self.fixture())
        self.assertEqual(result["state"],"PASS")
        self.assertEqual(result["expected_member_hours"],14688)
        self.assertFalse(result["scientific_skill_verified"])

    def test_missing_extra_or_partial_site_fails(self):
        name=sorted(replay.EXPECTED_SITES)[0]
        for kind in ("missing","extra","members","hours","denominator","rejection"):
            with self.subTest(kind=kind):
                doc=copy.deepcopy(self.fixture())
                sites=doc["sites"]
                if kind=="missing":
                    sites.pop(name)
                elif kind=="extra":
                    sites["other"]=sites[name]
                elif kind=="members":
                    sites[name]["revised_complete_members"]=50
                elif kind=="hours":
                    sites[name]["valid_hours"]=3671
                elif kind=="denominator":
                    sites[name].update(valid_hours=3600,expected_hours=3600)
                else:
                    sites[name]["revised_rejection_hours"]={"LOW_SUN_GUARD":1}
                self.assertEqual(replay.acceptance(doc)["state"],"FAIL")

    def test_short_period_never_passes(self):
        doc=self.fixture()
        doc["period"][1]="2026-12-22T23:00:00+00:00"
        self.assertEqual(replay.acceptance(doc)["state"],"FAIL")

    def test_duplicate_time_axis_never_passes(self):
        start=replay.dt.datetime(2026,12,20,tzinfo=replay.dt.timezone.utc)
        self.assertEqual(replay.audit(["2026-12-20T01:00"]*2,{},None,None,
                                     start,start+replay.dt.timedelta(hours=72))["state"],"UNKNOWN")

    def test_physical_guardrails(self):
        replay.selftest()
