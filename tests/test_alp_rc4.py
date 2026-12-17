import json
import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_rc4 import observations,psychro,metrics,utc,CODES,window_metrics


class TestRC4(unittest.TestCase):
    def fixture(self):
        meta=[{"codi_variable":k,"nom_variable":v[0],"unitat":v[1]} for k,v in CODES.items()]
        rows=[{"codi_estacio":"ZD","codi_variable":k,"data_lectura":f"2026-12-14T09:{m}:00",
               "valor_lectura":v,"codi_estat":"V","codi_base":"SH"}
              for m in ("00","30") for k,v in (("32","-5"),("33","90"),("34","750"))]
        return rows,json.dumps(meta).encode()

    def test_complete_qc(self):
        rows,meta=self.fixture()
        r,_=observations(json.dumps(rows).encode(),meta,datetime(2026,12,17,tzinfo=timezone.utc))
        self.assertEqual(len(r),2)
        self.assertEqual(r["ZD",utc("2026-12-14T09:00Z"),"temperature_c"]["value"],-5)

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
