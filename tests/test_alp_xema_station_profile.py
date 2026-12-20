from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import unittest
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_xema_station_profile as p


class StationPilot(unittest.TestCase):
    def test_existing_points_are_not_station_aligned(self):
        r=p.preflight()
        self.assertEqual(set(r),{"DP","Z3","Z9"})
        self.assertFalse(any(x["within_radius"] for x in r.values()))
        self.assertAlmostEqual(r["DP"]["distance_km"],4.8657,places=3)

    def test_exact_requested_location(self):
        run=datetime(2026,12,18,9,tzinfo=timezone.utc)
        from urllib.parse import urlsplit,parse_qs
        q=parse_qs(urlsplit(p.url_for("icon_eu","DP",run)).query)
        self.assertEqual(q["latitude"],[str(p.STATIONS["DP"]["lat"])])
        self.assertEqual(q["longitude"],[str(p.STATIONS["DP"]["lon"])])
        self.assertEqual(q["elevation"],["nan"])
        self.assertEqual(q["wind_speed_unit"],["ms"])
        fields=q["hourly"][0].split(",")
        self.assertEqual(len(fields),len(set(fields)))
        self.assertTrue(set(p.WIND_FIELDS)<=set(fields))
        self.assertTrue(set(p.FIELDS)<=set(fields))

    def test_429_stops_all_models(self):
        calls=[]
        def limited(url):
            calls.append(url)
            raise HTTPError(url,429,"rate limit",{},None)
        r,raw=p.capture(getter=limited,clock=lambda:datetime(2026,12,19,12,tzinfo=timezone.utc),sleep=lambda _:None)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["models"]["meteofrance_arome_france"]["state"],"NOT_REQUESTED_AFTER_RATE_LIMIT")
        self.assertEqual(raw,{})
        self.assertFalse(r["operational_release_ready"])

    def test_no_past_or_filled_samples(self):
        run=datetime(2026,12,18,9,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,18,14,tzinfo=timezone.utc)
        st=p.STATIONS["DP"]
        raw=json.dumps({"latitude":st["lat"],"longitude":st["lon"],"elevation":1200,
                        "utc_offset_seconds":0,"hourly":{"time":["2026-12-18T14:00","2026-12-18T15:00"]}}).encode()
        out=p.summarize(raw,"icon_eu","DP",run,cutoff)
        self.assertEqual(len(out["samples"]),1)
        self.assertEqual(out["samples"][0]["matures_no_earlier_than_utc"],"2026-12-20T15:00:00+00:00")
        self.assertIsNone(out["samples"][0]["temperature_c"])
        self.assertEqual(out["observation_matching_state"],"NOT_EXECUTED")


    def test_hourly_means_keep_missing_and_refuse_gaps(self):
        def sample(h,v):
            return {"valid_at_utc":f"2026-12-18T{h:02d}:00:00+00:00","temperature_c":v}
        x=p.hourly_mean_candidates([sample(14,-2),sample(15,2),sample(16,None),sample(18,1)])
        self.assertEqual(len(x),2)
        self.assertEqual(x[0]["temperature_mean_estimate_c"],0)
        self.assertIsNone(x[1]["temperature_mean_estimate_c"])
        self.assertFalse(x[0]["native_mean"])
        self.assertEqual(x[0]["matures_no_earlier_than_utc"],"2026-12-20T15:00:00+00:00")

    def test_below_surface_preserves_only_baselines(self):
        run=datetime(2026,12,19,12,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,19,16,49,tzinfo=timezone.utc)
        st=p.STATIONS["DP"]
        row={"latitude":st["lat"],"longitude":st["lon"],"elevation":1163,
             "utc_offset_seconds":0,
             "hourly":{"time":["2026-12-19T17:00","2026-12-19T18:00","2026-12-19T19:00"],
                       "temperature_2m":[5.,7.,None],"dew_point_2m":[4.,6.,None],
                       "surface_pressure":[870.,870.,None]},
             "hourly_units":{"temperature_2m":"°C","dew_point_2m":"°C","surface_pressure":"hPa"}}
        result=p.summarize(json.dumps(row).encode(),"meteofrance_arome_france","DP",run,cutoff,
                           evaluation_height_m=1098)
        self.assertEqual(result["known_temperature_samples"],0)
        self.assertEqual(result["vertical_qc_counts"],{"BELOW_MODEL_SURFACE":3})
        self.assertEqual(result["surface_temperature_qc_counts"],{"OK":2,"MISSING_OR_NONFINITE":1})
        candidates=result["experimental_baseline_hourly_mean_candidates"]
        self.assertAlmostEqual(candidates["raw"][0]["temperature_mean_estimate_c"],6.)
        self.assertAlmostEqual(candidates["fixed"][0]["temperature_mean_estimate_c"],6.+.0065*67)
        self.assertIsNone(candidates["fixed"][1]["temperature_mean_estimate_c"])
        self.assertIsNone(result["experimental_hourly_mean_candidates"][0]["temperature_mean_estimate_c"])
        station={"state":"CAPTURED_UNATTESTED",**result}
        info={"state":"CAPTURED_UNATTESTED","cycle_requested_utc":run.isoformat(),
              "cycle_after_utc":run.isoformat(),"stations":{"DP":station}}
        capture={"completed_at_utc":cutoff.isoformat(),"models":{"arome":info}}
        self.assertEqual(p.archive_eligible_counts(capture,cutoff)["arome"]["DP"]["known_future_after_readback"],0)
        self.assertEqual(p.archive_baseline_counts(capture,cutoff)["arome"]["DP"],
                         {"raw":1,"fixed":1,"common_raw_fixed":1})
        info["state"]="CYCLE_CHANGED_UNKNOWN"
        self.assertEqual(p.archive_baseline_counts(capture,cutoff)["arome"]["DP"]["common_raw_fixed"],0)

    def test_missing_surface_never_creates_baseline(self):
        run=datetime(2026,12,19,6,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,19,16,49,tzinfo=timezone.utc)
        st=p.STATIONS["Z3"]
        row={"latitude":st["lat"],"longitude":st["lon"],"elevation":1952,
             "utc_offset_seconds":0,
             "hourly":{"time":["2026-12-19T17:00","2026-12-19T18:00"],
                       "temperature_2m":[None,None],"temperature_700hPa":[-2.,-3.],
                       "relative_humidity_700hPa":[60,60],"geopotential_height_700hPa":[2941.,2940.]},
             "hourly_units":{"temperature_2m":"undefined","temperature_700hPa":"°C",
                             "relative_humidity_700hPa":"%","geopotential_height_700hPa":"m"}}
        out=p.summarize(json.dumps(row).encode(),"ncep_gfs025","Z3",run,cutoff,
                        evaluation_height_m=2231)
        self.assertEqual(out["vertical_qc_counts"],{"NO_BRACKET":2})
        for method in ("raw","fixed"):
            self.assertIsNone(out["experimental_baseline_hourly_mean_candidates"][method][0]["temperature_mean_estimate_c"])
        self.assertEqual(out["known_temperature_samples"],0)

    def test_archive_gate_is_strict_and_rejects_unstable_cycle(self):
        def sample(h):
            return {"valid_at_utc":f"2026-12-18T{h:02d}:00:00+00:00","temperature_c":-2}
        windows=p.hourly_mean_candidates([sample(h) for h in (14,15,16,17)])
        station={"state":"CAPTURED_UNATTESTED","experimental_hourly_mean_candidates":windows}
        info={"state":"CAPTURED_UNATTESTED","cycle_requested_utc":"2026-12-18T09:00:00+00:00",
              "cycle_after_utc":"2026-12-18T09:00:00+00:00","stations":{"DP":station}}
        result={"completed_at_utc":"2026-12-18T14:00:00+00:00","models":{"icon_eu":info}}
        cutoff=datetime(2026,12,18,15,tzinfo=timezone.utc)
        self.assertEqual(p.archive_eligible_counts(result,cutoff)["icon_eu"]["DP"]["known_future_after_readback"],1)
        info["state"]="CYCLE_CHANGED_UNKNOWN"
        self.assertEqual(p.archive_eligible_counts(result,cutoff)["icon_eu"]["DP"]["known_future_after_readback"],0)
        with self.assertRaises(ValueError):
            p.archive_eligible_counts(result,datetime(2026,12,18,13,tzinfo=timezone.utc))

    def test_private_readback_seal_and_hash(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from archive_store import LocalStore
        result={"completed_at_utc":"2026-12-18T14:00:00+00:00","models":{},"attempts":0,
                "raw_sha256":{"source.json":p.digest(b"{}")}}
        with TemporaryDirectory() as td, patch("alp_operate.quota_gate"):
            store=LocalStore(td)
            out=p.persist(store,result,{"source.json":b"{}"},clock=lambda:datetime(2026,12,18,15,tzinfo=timezone.utc))
            seal=store.get(out["readback_receipt_path"])
            self.assertEqual(p.digest(seal),out["readback_receipt_sha256"])
            data=json.loads(seal)
            self.assertEqual(data["manifest_sha256"],out["manifest_sha256"])
            self.assertFalse(data["independent_prospective_time_verified"])
            self.assertEqual(p.digest(store.get(out["path"])),out["manifest_sha256"])


    def test_xema_utc_start_labels_qc_and_maturity(self):
        from datetime import timedelta
        a=datetime(2026,12,11,14,tzinfo=timezone.utc)
        meta=[{"codi_variable":"32","nom_variable":"Temperatura","unitat":"°C"}]
        def row(minutes,v,state="V"):
            return {"codi_estacio":"DP","codi_variable":"32","codi_base":"SH",
                    "data_lectura":(a+timedelta(minutes=minutes)).replace(tzinfo=None).isoformat(),
                    "valor_lectura":str(v),"codi_estat":state}
        rows=[row(0,-2),row(30,2),row(60,4),row(90,6,"T"),row(120,1),row(150,3),row(150,3),
              row(180,-3),row(210,-1)]
        b=a+timedelta(hours=4)
        x=p.observed_hourly_temperature(rows,meta,"DP",a,b,a+timedelta(hours=51))
        self.assertEqual([v["state"] for v in x],["VALID","UNKNOWN","UNKNOWN","NOT_MATURE"])
        self.assertEqual([v["temperature_mean_c"] for v in x],[0,None,None,None])
        self.assertEqual(x[0]["valid_to_utc"],"2026-12-11T15:00:00+00:00")
        with self.assertRaises(ValueError):
            p.observed_hourly_temperature(rows,[dict(meta[0],unitat="K")],"DP",a,b,b)
        with self.assertRaises(ValueError):
            p.observed_hourly_temperature(rows,meta,"unapproved",a,b,b)

    def test_gfs_is_opt_in_and_total_attempts_bounded(self):
        from urllib.parse import urlsplit, parse_qs
        run=datetime(2026,12,18,9,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,18,14,tzinfo=timezone.utc)
        for enabled, maximum in ((False,10),(True,15)):
            calls=[]
            def getter(url):
                calls.append(url)
                if "/static/meta.json" in url:
                    return json.dumps({"last_run_initialisation_time":run.timestamp()}).encode()
                q=parse_qs(urlsplit(url).query)
                return json.dumps({"latitude":float(q["latitude"][0]),"longitude":float(q["longitude"][0]),
                    "elevation":1200,"utc_offset_seconds":0,"hourly":{"time":["2026-12-18T15:00"]}}).encode()
            r,raw=p.capture(getter=getter,clock=lambda:cutoff,sleep=lambda _:None,include_gfs=enabled)
            self.assertEqual(len(calls),maximum)
            self.assertEqual(r["attempts"],r["max_requests"])
            self.assertEqual(len(raw),maximum)
            self.assertEqual(p.GFS in r["models"],enabled)
            self.assertEqual(any("models=ncep_gfs025" in u for u in calls),enabled)
            self.assertTrue(r["xema_label_semantics"]["verified_in_catalog"])
            self.assertFalse(r["observation_interval_verified"])


    def test_native_wind_units_ranges_and_missing(self):
        def row(speed,direction,unit):
            return {"hourly":{"time":["2026-12-19T15:00"],"wind_speed_10m":[speed],
                              "wind_direction_10m":[direction]},
                    "hourly_units":{"wind_speed_10m":unit,"wind_direction_10m":"°"}}
        a=p.native_wind(row(36,360,"km/h"),"icon_eu",0)
        self.assertEqual(a["grid_wind_ms"],10)
        self.assertEqual(a["wind_from_deg"],360)
        self.assertEqual(a["state"],"GRID_WIND_KNOWN")
        self.assertIsNone(a["local_wind_ms"])
        self.assertFalse(a["terrain_adjusted"])
        for speed,direction,unit in ((-1,0,"m/s"),(1,361,"m/s"),(1,0,"mph"),(None,0,"m/s"),(1,None,"m/s")):
            b=p.native_wind(row(speed,direction,unit),"icon_eu",0)
            self.assertEqual(b["state"],"UNKNOWN")
            self.assertIsNone(b["local_wind_ms"])
        self.assertEqual(p.native_wind(row(0,0,"m/s"),"icon_eu",0)["grid_wind_ms"],0)

    def test_wind_and_temperature_have_same_raw_lineage(self):
        run=datetime(2026,12,19,9,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,19,14,tzinfo=timezone.utc)
        st=p.STATIONS["DP"]
        raw=json.dumps({"latitude":st["lat"],"longitude":st["lon"],"elevation":1200,
                        "utc_offset_seconds":0,
                        "hourly":{"time":["2026-12-19T14:00","2026-12-19T15:00","2026-12-19T16:00"],
                                  "wind_speed_10m":[1,4,None],"wind_direction_10m":[90,180,270]},
                        "hourly_units":{"wind_speed_10m":"m/s","wind_direction_10m":"°"}}).encode()
        out=p.summarize(raw,"icon_eu","DP",run,cutoff)
        self.assertEqual(len(out["samples"]),2)
        self.assertEqual(out["known_native_wind_samples"],1)
        self.assertEqual(out["known_temperature_and_native_wind_samples"],0)
        self.assertEqual(out["samples"][0]["native_wind"]["grid_wind_ms"],4)
        self.assertEqual(out["samples"][1]["native_wind"]["state"],"UNKNOWN")
        self.assertEqual(out["source_sha256"],out["wind_source_sha256"])
        self.assertEqual(out["wind_source_sha256"],p.digest(raw))


    def test_expanded_capture_exact_plan_and_explicit_budget(self):
        from urllib.parse import urlsplit, parse_qs
        from alp_rc4_request_plan import plan
        run=datetime(2026,12,19,9,tzinfo=timezone.utc)
        cutoff=datetime(2026,12,19,14,tzinfo=timezone.utc)
        calls=[]
        def getter(url):
            calls.append(url)
            if "/static/meta.json" in url:
                return json.dumps({"last_run_initialisation_time":run.timestamp()}).encode()
            q=parse_qs(urlsplit(url).query)
            return json.dumps({"latitude":float(q["latitude"][0]),"longitude":float(q["longitude"][0]),
                "elevation":1200,"utc_offset_seconds":0,"hourly":{"time":["2026-12-19T15:00"]}}).encode()
        with self.assertRaises(ValueError):
            p.capture(getter=getter,unified=True)
        self.assertEqual(calls,[])
        result,raw=p.capture(getter=getter,clock=lambda:cutoff,sleep=lambda _:None,unified=True,budget=23)
        expected=plan("unified",budget=23)
        self.assertEqual(result["request_plan"],expected)
        self.assertEqual(result["attempts"],23)
        self.assertEqual(len(raw),23)
        self.assertEqual(calls,[x["url"] for x in result["attempted_requests"]])
        for url,entry in zip(calls,expected["requests"],strict=True):
            if entry["kind"]=="profile":
                q=parse_qs(urlsplit(url).query)
                self.assertEqual(q["models"],[entry["model"]])
                self.assertEqual(q["latitude"],[str(entry["latitude"])])
                self.assertEqual(q["longitude"],[str(entry["longitude"])])
                self.assertEqual(q["hourly"][0].split(","),entry["fields"])
                self.assertEqual(result["models"][entry["model"]]["stations"][entry["station_id"]]["evaluation_height_m"],
                                 entry["evaluation_height_m"])
            else:
                self.assertEqual(url,p.META.format(entry["component"]))
        self.assertEqual(len(set(x["name"] for x in result["attempted_requests"])),23)

    def test_expanded_mid_profile_429_stops_all_requests(self):
        run=datetime(2026,12,19,9,tzinfo=timezone.utc)
        calls=[]
        def getter(url):
            calls.append(url)
            if len(calls)==1:
                return json.dumps({"last_run_initialisation_time":run.timestamp()}).encode()
            raise HTTPError(url,429,"rate limit",{},None)
        r,raw=p.capture(getter=getter,clock=lambda:run,sleep=lambda _:None,unified=True,budget=23)
        self.assertEqual(r["attempts"],2)
        self.assertEqual(len(raw),1)
        self.assertEqual(r["models"]["ecmwf_ifs025"]["state"],"RATE_LIMITED_UNATTESTED")
        self.assertEqual(r["models"]["icon_eu"]["state"],"NOT_REQUESTED_AFTER_RATE_LIMIT")
        self.assertFalse(r["operational_release_ready"])
