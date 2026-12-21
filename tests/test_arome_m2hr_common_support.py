import sys
import unittest
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_m2hr_common_support import evaluate, MODELS, STATION_IDS

class CommonSupport(unittest.TestCase):
    def test_not_mature(self):
        s={(sid,l):{k:float(l) for k in MODELS} for sid in STATION_IDS for l in range(7)}
        d=evaluate(s,None,None,datetime(2026,12,21,13,tzinfo=timezone.utc))
        self.assertEqual(d["potential_common_hours"],18)
        self.assertEqual(d["common_hours"],0)
        self.assertEqual(d["rows"][0]["predicted_hour_mean_c"]["M0"],.5)
        self.assertTrue(all(r["state"]=="NOT_MATURE" for r in d["rows"]))
    def test_mature_no_observation(self):
        s={(sid,l):{k:0. for k in MODELS} for sid in STATION_IDS for l in range(7)}
        d=evaluate(s,None,None,datetime(2026,12,23,tzinfo=timezone.utc))
        self.assertTrue(all(r["state"]=="UNKNOWN_OBSERVATION" for r in d["rows"]))
        self.assertIsNone(d["descriptive_errors"]["M0"]["mae_c"])
    def test_common_denominator(self):
        s={(sid,l):{k:1. for k in MODELS} for sid in STATION_IDS for l in range(7)}
        s["DP",0]["M2HR"]=None
        obs=[{"codi_estacio":sid,"codi_variable":"32","codi_base":"SH","codi_estat":"V","data_lectura":f"2026-12-20T{h:02d}:{m:02d}:00","valor_lectura":2} for sid in STATION_IDS for h in range(12,18) for m in (0,30)]
        meta=[{"codi_variable":32,"nom_variable":"Temperatura","unitat":"°C"}]
        d=evaluate(s,obs,meta,datetime(2026,12,23,tzinfo=timezone.utc))
        self.assertEqual(d["common_hours"],17)
        self.assertEqual(d["descriptive_errors"]["M0"]["bias_c"],-1)
