import json
import sys
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_rc4 import (observations,psychro,metrics,utc,CODES,window_metrics,
                     acquire,derive,match,digest,canonical,STATIONS)


class TestRC4(unittest.TestCase):
    def fixture(self):
        meta=[{"codi_variable":k,"nom_variable":v[0],"unitat":v[1]} for k,v in CODES.items()]
        rows=[{"codi_estacio":"ZD","codi_variable":k,"data_lectura":f"2026-12-14T09:{m}:00",
               "valor_lectura":v,"codi_estat":"V","codi_base":"SH"}
              for m in ("00","30") for k,v in (("32","-5"),("33","90"),("34","750"))]
        return rows,json.dumps(meta).encode()

    def test_complete_qc(self):
        rows,meta=self.fixture()
        r,qc=observations(json.dumps(rows).encode(),meta,datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertEqual(len(r),1)
        self.assertEqual(r["ZD",utc("2026-12-14T09:00Z"),"temperature_c"]["value"],-5)
        self.assertEqual(qc["TW_BLOCKED_PRESSURE_REFERENCE_UNVERIFIED"],1)
        self.assertNotIn(("ZD",utc("2026-12-14T09:00Z"),"wet_bulb_c"),r)

    def test_qc_missing(self):
        rows,meta=self.fixture()
        rows[0].pop("codi_estat")
        r,_=observations(json.dumps(rows).encode(),meta,datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertEqual(r,{})

    def test_duplicate(self):
        rows,meta=self.fixture()
        r,_=observations(json.dumps(rows+[rows[0]]).encode(),meta,datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertEqual(r,{})

    def test_not_mature(self):
        rows,meta=self.fixture()
        r,_=observations(json.dumps(rows).encode(),meta,datetime(2026,12,15,tzinfo=timezone.utc))
        self.assertEqual(r,{})

    def test_bad_metadata(self):
        rows,_=self.fixture()
        with self.assertRaises(ValueError):
            observations(json.dumps(rows).encode(),b"[]",datetime(2026,12,17,tzinfo=timezone.utc))

    def test_no_pressure_no_tw(self):
        self.assertIsNone(psychro(-5,-6,None))

    def test_contiguous_windows(self):
        rows=[{"model":"ifs","station":"ZD","cycle":"2026-12-14T00:00Z",
               "variable":"wet_bulb_c","valid_from":f"2026-12-14T{h:02d}:00Z",
               "valid_to":f"2026-12-14T{h+1:02d}:00Z","lead_h":h,
               "observation":{"value":-5},"variants":{"raw":-1,"vertical":-5}}
              for h in range(8,12)]
        r=window_metrics({"pairs":rows})
        self.assertEqual(len(r),2)
        self.assertTrue(all(x["raw"]["FN"]==1 and x["vertical"]["TP"]==1 for x in r))
        self.assertEqual(window_metrics({"pairs":rows[:2]+rows[3:]}),[])

    def test_empty_scores(self):
        self.assertFalse(metrics({"pairs":[]})["skill_verified"])
        self.assertEqual(metrics({"pairs":[]})["groups"],[])

    def test_icon_advertised_component_uses_dwd_metadata(self):
        urls=[]
        def fake_get(url):
            urls.append(url)
            raise OSError("offline")
        with tempfile.TemporaryDirectory() as tmp:
            acquire(Path(tmp)/"forecasts",get=fake_get,
                    now=lambda:datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertTrue(any("/data/dwd_icon_eu/static/meta.json" in u for u in urls))
        self.assertFalse(any("/data/icon_eu/static/meta.json" in u for u in urls))

    def test_icon_frozen_match_obeys_qc_and_chronology(self):
        run=utc("2026-12-14T08:00Z")
        acquired=utc("2026-12-14T08:05Z")
        captured=utc("2026-12-14T08:10Z")
        published=utc("2026-12-14T08:15Z")
        asof=utc("2026-12-17T00:00Z")
        h={"time":["2026-12-14T09:00","2026-12-14T10:00"],
           "temperature_2m":[-2,-2],"dew_point_2m":[-4,-4],
           "surface_pressure":[830,830],"temperature_800hPa":[-6,-6],
           "relative_humidity_800hPa":[80,80],"geopotential_height_800hPa":[2500,2500]}
        units={"temperature_2m":"°C","dew_point_2m":"°C","surface_pressure":"hPa",
               "temperature_800hPa":"°C","relative_humidity_800hPa":"%","geopotential_height_800hPa":"m"}
        row={"latitude":STATIONS["Z3"]["lat"],"longitude":STATIONS["Z3"]["lon"],
             "elevation":1600,"utc_offset_seconds":0,"hourly":h,"hourly_units":units}
        raw=canonical(row)
        meta=canonical({"last_run_initialisation_time":run.timestamp()})
        derived=derive(row,STATIONS["Z3"],"icon_eu",run,captured)
        entry={"state":"CAPTURED","raw_file":"icon_eu-Z3.json","raw_sha256":digest(raw),
               "captured_at":captured.isoformat(),**derived}
        receipt={"schema":"alp-rc4-stations/1","stations":STATIONS,
                 "models":{"icon_eu":{"cycle":run.isoformat(),"meta_acquired_at":acquired.isoformat(),
                           "meta_sha256":digest(meta),"stations":{"Z3":entry}}}}
        rows,obs_meta=self.fixture()
        for r in rows:
            r["codi_estacio"]="Z3"
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/"receipt.json").write_bytes(canonical(receipt))
            (folder/"icon_eu-meta.json").write_bytes(meta)
            (folder/"icon_eu-Z3.json").write_bytes(raw)
            result=match(folder,canonical(rows),obs_meta,asof,published,digest(canonical(receipt)))
            self.assertEqual({r["variable"] for r in result["pairs"]},{"temperature_c"})
            self.assertFalse(result["pressure_reference_verified"])
            self.assertEqual(result["observed_tw_status"],"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED")
            self.assertTrue(all(r["model"]=="icon_eu" for r in result["pairs"]))
            late=match(folder,canonical(rows),obs_meta,asof,utc("2026-12-14T09:30Z"),
                       digest(canonical(receipt)))
            self.assertEqual(late["pairs"],[])
            rows[0].pop("codi_estat")
            rejected=match(folder,canonical(rows),obs_meta,asof,published,digest(canonical(receipt)))
            self.assertEqual(rejected["pairs"],[])


    def test_temperature_does_not_depend_on_pressure_or_humidity_metadata(self):
        rows,meta=self.fixture()
        meta=json.dumps([m for m in json.loads(meta) if m["codi_variable"]=="32"]).encode()
        rows=[r for r in rows if r["codi_variable"]=="32"]
        r,qc=observations(json.dumps(rows).encode(),meta,datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertEqual(len(r),1)
        self.assertEqual(qc["TW_BLOCKED_PRESSURE_REFERENCE_UNVERIFIED"],1)

    def test_legacy_tw_pairs_cannot_be_scored(self):
        with self.assertRaisesRegex(ValueError,"pressure reference unverified"):
            metrics({"pairs":[{"variable":"wet_bulb_c"}],"pressure_reference_verified":True})
        out=metrics({"pairs":[]})
        self.assertEqual(out["wet_bulb_window_contingency"],[])
        self.assertFalse(out["pressure_reference_verified"])
        self.assertEqual(out["observed_tw_status"],"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED")
