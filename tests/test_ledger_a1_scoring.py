"""A1.5 deterministic metrics and fail-closed synthetic tests."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import ledger_a1_scoring as s  # noqa: E402


def row(i=0,obs=0.0,raw=2.0,down=1.0):
    a=f"2026-12-17T{12+i:02d}:00:00Z"
    b=f"2026-12-17T{13+i:02d}:00:00Z"
    return {"pair_id":str(i),"model":"ecmwf_ifs025","track":"ALIGNED","station_id":"mf-09024004",
            "variable":"precipitation_mm","valid_from":a,"valid_to":b,
            "run_requested_at":"2026-12-17T00:00:00Z","cutoff_at":"2026-12-17T10:00:00Z",
            "published_at":"2026-12-17T10:05:00Z","lead_hours":12+i,
            "observation":{"value":obs,"qc":"1","row_sha256":"a"*64},
            "variants":{"raw_provider":raw,"provider_downscaled":down}}


def snap(rows):
    return {"kind":"A1_EXPERIMENTAL_MATCH_SNAPSHOT","as_of":"2026-12-20T14:00:00Z",
            "campaign_started":False,"official_ledger_records":0,"pairs":rows,
            "counts":{"MATCHED_EXPERIMENTAL":len(rows)}}


class Scoring(unittest.TestCase):
    def test_empty_never_zero_error(self):
        r=s.score(snap([]))
        self.assertEqual(r["status"],"NO_MATURE_MATCHES")
        self.assertEqual(r["groups"],[])
        self.assertIsNone(r["probabilistic_metrics"]["Brier"])

    def test_common_sample(self):
        r=s.score(snap([row(),row(1,2.0,1.0,2.0)]))["groups"][0]
        self.assertEqual(r["variants"]["raw_provider"]["mae"],1.5)
        self.assertEqual(r["variants"]["raw_provider"]["bias"],0.5)
        self.assertAlmostEqual(r["variants"]["raw_provider"]["rmse"],(2.5)**0.5)
        self.assertEqual(r["variants"]["provider_downscaled"]["mae"],0.5)
        self.assertEqual(r["paired_comparisons"][0]["mae_reduction"],1)
        self.assertEqual(r["variants"]["raw_provider"]["events"][0]["TP"],1)
        self.assertEqual(r["variants"]["raw_provider"]["events"][0]["FP"],1)
        self.assertIsNone(r["variants"]["raw_provider"]["events"][1]["POD"])

    def test_c_track_separate_and_no_missing_variant(self):
        a=row();b=copy.deepcopy(a);b["pair_id"]="c";b["track"]="RESIDUAL_C"
        b["variants"]["system_experimental_c"]=0.5
        result=s.score(snap([a,b]))
        self.assertEqual(result["unique_observation_windows"],1)
        self.assertEqual(len(result["groups"]),2)
        del b["variants"]["provider_downscaled"]
        with self.assertRaises(ValueError):
            s.score(snap([b]))

    def test_duplicate_identity_and_revision(self):
        a=row();b=copy.deepcopy(a);b["pair_id"]="different"
        with self.assertRaises(ValueError):
            s.score(snap([a,b]))
        b["track"]="RESIDUAL_C";b["variants"]["system_experimental_c"]=0.5
        b["observation"]["value"]=1
        with self.assertRaises(ValueError):
            s.score(snap([a,b]))

    def test_lookahead_and_bad_qc(self):
        for field,value in (("published_at","2026-12-17T12:00:00Z"),("lead_hours",7)):
            a=row();a[field]=value
            with self.assertRaises(ValueError):
                s.score(snap([a]))
        a=row();a["observation"]["qc"]="9"
        with self.assertRaises(ValueError):
            s.score(snap([a]))


if __name__=="__main__":
    unittest.main()
