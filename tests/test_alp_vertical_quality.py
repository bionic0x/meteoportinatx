"""ALP: vertical quality provenance without extrapolation, zero-filling or promotion."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_microclimate import exclusion,select_models,field_state,vertical_evidence,coverage_status,evaluate_record
from alp_forecast import axis_at,excluded_models,profile_summary
from alp_refresh import fresh

NOW=datetime(2026,12,17,9,10,tzinfo=timezone.utc)

def point(with_pressure=True):
    hourly={"time":["2026-12-17T10:00"],"temperature_2m":[-2.0],
            "dew_point_2m":[-5.0],"surface_pressure":[830.0]}
    units={"temperature_2m":"°C","dew_point_2m":"°C","surface_pressure":"hPa"}
    if with_pressure:
        hourly.update({"temperature_800hPa":[-6.0],"relative_humidity_800hPa":[80.0],
                       "geopotential_height_800hPa":[2000.0]})
        units.update({"temperature_800hPa":"°C","relative_humidity_800hPa":"%",
                      "geopotential_height_800hPa":"m"})
    return {"elevation":1600.0,"utc_offset_seconds":0,"hourly":hourly,"hourly_units":units}

def record(complete):
    return {"pista":"perfiles","tipo":"perfil","modelo":"ecmwf_ifs025",
            "tiempos":{"inicializacion_estado":"OK",
                       "inicializacion_utc":"2026-12-17T00:00:00Z",
                       "captura_utc":"2026-12-17T07:00:00Z",
                       "descarga_utc":"2026-12-17T07:05:00Z"},
            "original":{"json":[point(complete),point(complete)]},
            "puntos":[{"id":"masella","cota_proveedor_m":1600.0},
                      {"id":"la_molina","cota_proveedor_m":1600.0}]}

GRID={name:[{"osm_id":name,"name":name,"altitude_bands_m":[1750]}]
      for name in ("masella","la-molina")}

class VerticalQC(unittest.TestCase):
    def test_quality_statuses_are_coverage_based(self):
        self.assertEqual(coverage_status(0,200),"NO_VERTICAL_COVERAGE")
        self.assertEqual(coverage_status(100,200),"PARTIAL_VERTICAL_COVERAGE")
        self.assertEqual(coverage_status(200,200),"VALID")
        self.assertEqual(coverage_status(0,0),"UNKNOWN_NO_TERRAIN_COVERAGE")
        with self.assertRaises(ValueError):
            coverage_status(201,200)

    def test_units_and_missing_fields_are_not_repaired(self):
        row=point(True)
        self.assertEqual(field_state(row,"ecmwf_ifs025","temperature_800hPa",0,("°C","C")),"OK")
        audit=vertical_evidence(row,"ecmwf_ifs025",[0])
        self.assertEqual(audit["columns"]["TWO_OR_MORE_LEVELS"],1)
        self.assertIn("geopotential_height_850hPa",audit["field_rejections"])
        broken={**row,"hourly_units":{**row["hourly_units"],"temperature_800hPa":"K"}}
        self.assertEqual(field_state(broken,"ecmwf_ifs025","temperature_800hPa",0,("°C","C")),
                         "UNIT_MISMATCH")
        evidence=vertical_evidence(broken,"ecmwf_ifs025",[0])
        self.assertEqual(evidence["field_rejections"]["temperature_800hPa"]["UNIT_MISMATCH"],1)
        self.assertEqual(evidence["columns"]["ONE_LEVEL_ONLY"],1)

    def test_real_model_name_can_have_no_vertical_coverage(self):
        bad=evaluate_record(record(False),GRID)
        for station in bad["stations"].values():
            self.assertEqual(station["quality"]["status"],"NO_VERTICAL_COVERAGE")
            self.assertEqual(station["quality"]["known_piste_hours"],0)
            self.assertIn("relative_humidity_800hPa",
                          station["quality"]["input_evidence"]["field_rejections"])
        good=evaluate_record(record(True),GRID)
        for station in good["stations"].values():
            self.assertEqual(station["quality"]["status"],"VALID")
            self.assertEqual(station["quality"]["known_piste_hours"],1)

    def test_quality_propagates_without_fabricated_blocks(self):
        bad=evaluate_record(record(False),GRID)
        micro={"schema":"alp-microclimate/1","models":[
            {**bad,"record_sha256":"synthetic"}]}
        profiles=profile_summary(micro,axis_at(NOW),NOW)
        self.assertEqual(profiles[0]["vertical_quality"]["masella"]["status"],"NO_VERTICAL_COVERAGE")
        self.assertEqual(profiles[0]["stations"]["masella"][0]["blocks"][0]["known_hours"],0)
        # A profile with a model name but no coverage cannot pass the private gate.
        forecast={"generated_at":NOW.isoformat(),
                  "last_hour_utc":"2026-12-27T09:00:00+00:00",
                  "profiles":[{**profiles[0],"downloaded_at":"2026-12-17T08:00:00+00:00"}],
                  "ensembles":[]}
        with self.assertRaisesRegex(ValueError,"missing first-block profile coverage"):
            fresh(forecast,NOW)

    def test_old_cycle_is_stale_and_missing_time_is_unknown(self):
        cases=(({},None),
               ({"inicializacion_utc":"2026-12-15T18:00:00Z"},"STALE"),
               ({"descarga_utc":None},"UNKNOWN"),
               ({"inicializacion_estado":"MIXTO"},"UNKNOWN"),
               ({"descarga_utc":"2026-12-17T06:59:00Z"},"UNKNOWN"),
               ({"captura_utc":"2026-12-16T23:59:00Z"},"UNKNOWN"))
        for change,status in cases:
            with self.subTest(change):
                rec=record(True);rec["tiempos"]={**rec["tiempos"],**change}
                why=exclusion(rec["tiempos"])
                self.assertEqual(why and why["status"],status)
                self.assertEqual(evaluate_record(rec,GRID) is None,status is not None)

    def test_36_hours_is_the_exact_limit(self):
        meta={**record(True)["tiempos"],"inicializacion_utc":"2026-12-15T19:05:00Z"}
        self.assertIsNone(exclusion(meta))
        self.assertEqual(exclusion({**meta,"descarga_utc":"2026-12-17T07:05:01Z"})["status"],"STALE")

    def test_model_dropped_by_age_stays_visible_per_resort(self):
        good={**evaluate_record(record(True),GRID),"record_sha256":"synthetic"}
        micro={"schema":"alp-microclimate/1","models":[good],"excluded_models":[]}
        self.assertEqual(excluded_models(micro,profile_summary(micro,axis_at(NOW),NOW),NOW),[])
        later=datetime(2026,12,18,13,tzinfo=timezone.utc)
        row,=excluded_models(micro,profile_summary(micro,axis_at(later),later),later)
        self.assertEqual(row["model"],"ecmwf_ifs025")
        self.assertEqual({d:s["status"] for d,s in row["stations"].items()},{"masella":"STALE","la-molina":"STALE"})
        early=datetime(2026,12,17,6,tzinfo=timezone.utc)  # captured "after now": incoherent, not old
        row,=excluded_models(micro,[],early)
        self.assertEqual(row["stations"]["masella"]["status"],"UNKNOWN")
        before={"model":"x","cycle":None,"stations":{}}
        self.assertEqual(excluded_models({**micro,"excluded_models":[before]},[good],NOW),[before])

    def test_every_archived_model_ends_accepted_or_explained(self):
        def rec(model,**change):
            r=record(True);r["modelo"]=model;r["tiempos"]={**r["tiempos"],**change};return r
        models,rejected=select_models([(rec("ecmwf_ifs025"),"a"),
            (rec("viejo",inicializacion_utc="2026-12-15T00:00:00Z"),"b"),
            (rec("mixto",inicializacion_estado="MIXTO"),"c"),
            (rec("ecmwf_ifs025",inicializacion_estado="MIXTO"),"d")],GRID)
        self.assertEqual([(m["model"],m["record_sha256"]) for m in models],[("ecmwf_ifs025","a")])
        self.assertEqual({r["model"]:r["stations"]["masella"]["status"] for r in rejected},{"viejo":"STALE","mixto":"UNKNOWN"})

    def test_release_receipt_names_the_models_left_out(self):
        good={**evaluate_record(record(True),GRID),"record_sha256":"synthetic"}
        ok={"model":"ok","cycle":good["cycle"],"capture":good["captured_at"],"downloaded_at":good["received_at"],
            "stations":{d:[{"blocks":[{"known_hours":24}]}] for d in GRID}}
        points={s+":"+l:{"blocks":[{"complete_members":10}]} for s in ("masella","la_molina") for l in ("base","upper")}
        before={"model":"antes","cycle":None,"stations":{}}
        forecast={"generated_at":NOW.isoformat(),"last_hour_utc":"2026-12-27T09:00:00+00:00",
                  "profiles":[ok,{**ok,"model":"viejo","cycle":"2026-12-15T00:00:00Z"}],
                  "excluded_profile_models":[before],"ensembles":[{**ok,"points":points}]}
        receipt=fresh(forecast,NOW)
        self.assertEqual(receipt["profile_models"],["ok"])
        self.assertEqual([m["model"] for m in receipt["excluded_profile_models"]],["antes","viejo"])
        self.assertEqual(receipt["excluded_profile_models"][1]["stations"]["masella"]["status"],"STALE")

if __name__=="__main__":
    unittest.main()
