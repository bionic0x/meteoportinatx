from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_rc4_private_baseline_replay as r
import alp_xema_station_profile as p
from archive_store import LocalStore


class PrivateBaselineReplayTests(unittest.TestCase):
    def fixture(self, store):
        def encode(x):
            return (json.dumps(x, sort_keys=True)+"\n").encode()
        model="meteofrance_arome_france"
        run=datetime(2026,12,19,12,tzinfo=timezone.utc)
        acquired=datetime(2026,12,19,16,47,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,19,16,49,tzinfo=timezone.utc)
        st=p.STATIONS["DP"]
        source=encode({"latitude":st["lat"],"longitude":st["lon"],"elevation":1163,
                       "utc_offset_seconds":0,
                       "hourly":{"time":["2026-12-19T17:00","2026-12-19T18:00","2026-12-19T19:00"],
                                 "temperature_2m":[5.,7.,None]},
                       "hourly_units":{"temperature_2m":"°C"}})
        meta=encode({"last_run_initialisation_time":run.timestamp()})
        raw={model+"-before.json":meta,model+"-after.json":meta,model+"-DP.json":source}
        hashes={name:p.digest(value) for name,value in raw.items()}
        for name,value in raw.items():
            h=hashes[name]
            store.put("alp/objects/"+h[:2]+"/"+h,value)
        row=p.summarize(source,model,"DP",run,acquired,evaluation_height_m=1098)
        row.pop("experimental_baseline_hourly_mean_candidates")
        manifest={"schema":"alp-xema-station-profile-pilot/1",
                  "completed_at_utc":acquired.isoformat(),"raw_sha256":hashes,
                  "models":{model:{"state":"CAPTURED_UNATTESTED",
                                  "cycle_requested_utc":run.isoformat(),"cycle_after_utc":run.isoformat(),
                                  "stations":{"DP":{"state":"CAPTURED_UNATTESTED","acquired_utc":acquired.isoformat(),**row}}}}}
        mr=encode(manifest); mh=p.digest(mr)
        store.put(r.PREFIX+mh+".json",mr)
        seal=encode({"schema":"alp-xema-station-profile-readback/1","manifest_sha256":mh,
                     "manifest_path":r.PREFIX+mh+".json","readback_verified":True,
                     "manifest_readback_at_utc":cutoff.isoformat(),"workflow_run_id":"fixture",
                     "future_candidates_after_readback":p.archive_eligible_counts(manifest,cutoff)})
        sh=p.digest(seal); store.put(r.PREFIX+"readback/"+sh+".json",seal)
        return mh,sh,hashes[model+"-DP.json"]

    def test_exact_restore_retrospective_only(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            mh,sh,_=self.fixture(store)
            result=r.replay(store,mh,sh)
            self.assertEqual(result["named_objects_verified"],3)
            self.assertEqual(result["unique_objects_verified"],2)
            self.assertEqual(len(result["records"]),1)
            rec=result["records"][0]
            self.assertAlmostEqual(rec["raw_c"],6.)
            self.assertAlmostEqual(rec["fixed_c"],6.4355)
            self.assertFalse(rec["score_eligible"])
            self.assertIsNone(rec["observed_c"])
            self.assertFalse(result["independent_prospective_time_verified"])
            self.assertFalse(result["operational"])

    def test_corrupt_source_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            mh,sh,h=self.fixture(store)
            path=Path(d)/"alp/objects"/h[:2]/h
            path.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError,"digest differs"):
                r.replay(store,mh,sh)


if __name__=="__main__":
    unittest.main()
