import json
import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_rc4_private_profile_adapter import adapt,digest
from alp_xema_station_profile import archive_eligible_counts, archive_baseline_counts, summarize
from alp_rc4 import STATIONS


def encode(x):
    return json.dumps(x,sort_keys=True,allow_nan=False).encode()


def fixture():
    run=datetime(2026,12,19,9,tzinfo=timezone.utc)
    acquired=datetime(2026,12,19,13,tzinfo=timezone.utc)
    completed=datetime(2026,12,19,13,30,tzinfo=timezone.utc)
    frozen=datetime(2026,12,19,14,tzinfo=timezone.utc)
    station=STATIONS["Z3"]
    model="icon_eu"
    meta=encode({"last_run_initialisation_time":run.timestamp()})
    raw=encode({"latitude":station["lat"],"longitude":station["lon"],"elevation":1600,"utc_offset_seconds":0,
                "hourly":{"time":[f"2026-12-19T{h}:00" for h in (14,15,16)],
                          "temperature_2m":[-2]*3,"dew_point_2m":[-4]*3,"surface_pressure":[830]*3,
                          "temperature_800hPa":[-6]*3,"relative_humidity_800hPa":[80]*3,
                          "geopotential_height_800hPa":[2500]*3},
                "hourly_units":{"temperature_2m":"°C","dew_point_2m":"°C","surface_pressure":"hPa",
                "temperature_800hPa":"°C","relative_humidity_800hPa":"%","geopotential_height_800hPa":"m"}})
    src={model+"-before.json":meta,model+"-after.json":meta,model+"-Z3.json":raw}
    entry={"state":"CAPTURED_UNATTESTED","acquired_utc":acquired.isoformat(),**summarize(raw,model,"Z3",run,acquired)}
    manifest={"schema":"alp-xema-station-profile-pilot/1","completed_at_utc":completed.isoformat(),
              "raw_sha256":{k:digest(v) for k,v in src.items()},
              "models":{model:{"state":"CAPTURED_UNATTESTED","cycle_requested_utc":run.isoformat(),
                               "cycle_after_utc":run.isoformat(),"stations":{"Z3":entry}}}}
    m=encode(manifest)
    seal={"schema":"alp-xema-station-profile-readback/1","manifest_sha256":digest(m),
          "manifest_path":"alp/runs/xema-station-profile/"+digest(m)+".json",
          "manifest_readback_at_utc":frozen.isoformat(),"readback_verified":True,
          "future_candidates_after_readback":archive_eligible_counts(manifest,frozen)}
    return m,encode(seal),src


class PrivateAdapterTests(unittest.TestCase):
    def test_derives_three_baselines_without_network_and_respects_readback(self):
        m,s,raw=fixture()
        out=adapt(m,s,raw,digest(m),digest(s))
        self.assertEqual(len(out["temperature_candidates"]),1)
        row=out["temperature_candidates"][0]
        self.assertEqual(row["valid_from"],"2026-12-19T15:00:00+00:00")
        self.assertEqual(set(row["variants"]),{"raw","fixed","vertical"})
        self.assertFalse(out["skill_verified"])
        self.assertFalse(out["independent_prospective_time_verified"])
        self.assertFalse(out["pressure_reference_verified"])

    def test_sealed_baselines_without_vertical_and_reject_tamper(self):
        m,s,raw=fixture()
        manifest,seal=json.loads(m),json.loads(s)
        model="icon_eu"
        info=manifest["models"][model]
        station=info["stations"]["Z3"]
        source=json.loads(raw[model+"-Z3.json"])
        source["elevation"]=2600
        raw[model+"-Z3.json"]=encode(source)
        manifest["raw_sha256"]={k:digest(v) for k,v in raw.items()}
        acquired=datetime.fromisoformat(station["acquired_utc"])
        run=datetime.fromisoformat(info["cycle_requested_utc"])
        frozen=datetime.fromisoformat(seal["manifest_readback_at_utc"])
        info["stations"]["Z3"]={"state":"CAPTURED_UNATTESTED","acquired_utc":acquired.isoformat(),
                                **summarize(raw[model+"-Z3.json"],model,"Z3",run,acquired,
                                            evaluation_height_m=STATIONS["Z3"]["elevation_m"]+2)}
        def reseal():
            mr=encode(manifest)
            seal.update(manifest_sha256=digest(mr),
                        manifest_path="alp/runs/xema-station-profile/"+digest(mr)+".json",
                        future_candidates_after_readback=archive_eligible_counts(manifest,frozen),
                        baseline_future_candidates_after_readback=archive_baseline_counts(manifest,frozen))
            sr=encode(seal)
            return mr,sr
        m,s=reseal()
        out=adapt(m,s,raw,digest(m),digest(s))
        self.assertEqual(len(out["temperature_candidates"]),1)
        self.assertEqual(set(out["temperature_candidates"][0]["variants"]),{"raw","fixed"})
        self.assertEqual(out["baseline_future_candidates_after_readback"][model]["Z3"]["common_raw_fixed"],1)
        self.assertFalse(out["skill_verified"])
        seal["baseline_future_candidates_after_readback"][model]["Z3"]["raw"]=99
        s=encode(seal)
        with self.assertRaisesRegex(ValueError,"baseline readback count mismatch"):
            adapt(m,s,raw,digest(m),digest(s))
        info["stations"]["Z3"]["samples"][0]["baseline_temperature_c"]["raw"]=99.
        m,s=reseal()
        with self.assertRaisesRegex(ValueError,"baseline source replay mismatch"):
            adapt(m,s,raw,digest(m),digest(s))

    def test_refuses_raw_tamper_and_wrong_seal(self):
        m,s,raw=fixture()
        with self.assertRaises(ValueError):
            adapt(m,s,raw,digest(m),"0"*64)
        raw["icon_eu-Z3.json"]=b"{}"
        with self.assertRaises(ValueError):
            adapt(m,s,raw,digest(m),digest(s))


    def test_expanded_model_is_allowed(self):
        from alp_rc4_private_profile_adapter import ALLOWED_MODELS
        self.assertIn("ecmwf_ifs025",ALLOWED_MODELS)
