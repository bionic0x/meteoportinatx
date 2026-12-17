import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_ensemble_matching as e  # noqa: E402

ST={"station_id":"mf-09024004"}
REC={"model":"ncep_gefs_seamless","station_id":ST["station_id"],"metadata_status":e.STABLE,
     "run_reported_at":"2026-12-17T06:00:00Z","cutoff_at":"2026-12-17T10:00:00Z",
     "published_at":"2026-12-17T10:05:00Z","valid_from":"2026-12-17T12:00:00Z",
     "valid_to":"2026-12-17T15:00:00Z","variable":"precipitation_3h_mm","members":[0]*31,
     "probabilities":{"1":0.0,"5":0.0},"capture_id":"1-1","manifest_sha256":"a"*64}
SNAP={"as_of":"2026-12-20T00:00:00Z"}


def hour(index,station,part,asof):
    if part["valid_to"] not in index:
        return None,"MISSING_LABEL"
    return {"value":index[part["valid_to"]],"source_acquired_at":"2026-12-19T00:00:00Z"},"MATCHED_EXPERIMENTAL"


class EnsembleMatching(unittest.TestCase):
    def test_exact_three_hours(self):
        index={f"2026-12-17T{h}:00:00Z":v for h,v in [(13,0),(14,1),(15,2)]}
        result=e.match([REC],SNAP,[ST],lambda _:index,hour)
        self.assertEqual(result["pairs"][0]["observation"]["value"],3)
        self.assertEqual(result["groups"][0]["CRPS"],3)
        self.assertEqual(result["groups"][0]["Brier"],{"1":1.0,"5":0.0})
        self.assertIsNone(result["groups"][0]["BSS"])
        e.verify(result,SNAP,[ST],lambda _:index,hour)
        del index["2026-12-17T14:00:00Z"]
        self.assertEqual(e.match([REC],SNAP,[ST],lambda _:index,hour)["counts"],{"MISSING_LABEL":1})

    def test_run_publication_and_maturity(self):
        for rec,expected in [(dict(REC,metadata_status="UNVERIFIED"),"UNVERIFIED_RUN"),
                             (dict(REC,published_at=REC["valid_from"]),"NOT_PUBLISHED_BEFORE_WINDOW"),
                             (dict(REC,members=[0]*30),"INCOMPLETE_MEMBERS")]:
            self.assertEqual(e.match([rec],SNAP,[ST],lambda _: {},hour)["counts"],{expected:1})
        self.assertEqual(e.match([REC],{"as_of":"2026-12-18T00:00:00Z"},[ST],lambda _: {},hour)["counts"],{"NOT_MATURE":1})

    def test_duplicate_first(self):
        later=dict(REC,capture_id="2-1",published_at="2026-12-17T10:10:00Z")
        index={f"2026-12-17T{h}:00:00Z":0 for h in (13,14,15)}
        result=e.match([later,REC],SNAP,[ST],lambda _:index,hour)
        self.assertEqual(result["pairs"][0]["capture_id"],"1-1")
        self.assertEqual(result["counts"]["REPEATED_FORECAST_ID"],1)
