import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_rc4_retrospective_common_support as r


def fixture():
    start=datetime(2026,12,19,17,tzinfo=timezone.utc)
    records=[]
    obs=[]
    for i in range(3):
        a=start+i*timedelta(hours=1)
        b=a+timedelta(hours=1)
        records.append({"model":"meteofrance_arome_france","station_id":"DP",
                        "cycle_requested_utc":"2026-12-19T12:00:00+00:00",
                        "valid_from_utc":a.isoformat(),"valid_to_utc":b.isoformat(),
                        "matures_no_earlier_than_utc":(b+timedelta(hours=48)).isoformat(),
                        "raw_c":5.,"fixed_c":6.,"observed_c":None,"score_eligible":False})
        for minute in (0,30):
            obs.append({"codi_estacio":"DP","codi_variable":"32","codi_base":"SH",
                        "codi_estat":"V" if i!=1 else "T",
                        "data_lectura":(a+timedelta(minutes=minute)).isoformat(),"valor_lectura":6.})
    replay={"schema":"alp-rc4-retrospective-baseline-replay/1",
            "original_readback_at_utc":"2026-12-19T16:49:29+00:00",
            "observation_matching_executed":False,"independent_prospective_time_verified":False,
            "scientific_skill_verified":False,"operational":False,
            "counts":{"meteofrance_arome_france":{"DP":{"common_raw_fixed":3}}},"records":records}
    meta=[{"codi_variable":32,"nom_variable":"Temperatura","unitat":"°C"}]
    return replay,obs,meta


def execute(replay,obs,meta,asof):
    raw=[json.dumps(x).encode() for x in (replay,obs,meta)]
    return r.diagnostic(raw[0],r.digest(raw[0]),raw[1],r.digest(raw[1]),
                        raw[2],r.digest(raw[2]),asof)


class CommonSupportTests(unittest.TestCase):
    def test_strict_common_support_and_maturity(self):
        replay,obs,meta=fixture()
        out=execute(replay,obs,meta,datetime(2026,12,21,19,tzinfo=timezone.utc))
        g=out["groups"][0]
        self.assertEqual((g["candidate_hours"],g["common_diagnostic_hours"],
                          g["unknown_observation_hours"],g["not_mature_hours"]),(3,1,1,1))
        self.assertEqual(g["descriptive_errors"]["raw"],{"bias_c":-1.,"mae_c":1.,"rmse_c":1.})
        self.assertEqual(g["descriptive_errors"]["fixed"],{"bias_c":0.,"mae_c":0.,"rmse_c":0.})
        self.assertFalse(out["ledger_eligible"])
        self.assertFalse(out["skill_verified"])
        self.assertTrue(all(x["score_eligible"] is False for x in out["rows"]))

    def test_duplicate_observation_and_no_mature_scores(self):
        replay,obs,meta=fixture()
        obs.append(dict(obs[0]))
        out=execute(replay,obs,meta,datetime(2026,12,21,18,tzinfo=timezone.utc))
        g=out["groups"][0]
        self.assertEqual(g["common_diagnostic_hours"],0)
        self.assertEqual(g["unknown_observation_hours"],1)
        self.assertEqual(g["not_mature_hours"],2)
        self.assertIsNone(g["descriptive_errors"]["raw"])
        self.assertIsNone(g["descriptive_errors"]["fixed"])

    def test_refuse_duplicate_forecasts_and_promoted_replay(self):
        replay,obs,meta=fixture()
        asof=datetime(2026,12,21,20,tzinfo=timezone.utc)
        replay["records"].append(dict(replay["records"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            execute(replay,obs,meta,asof)
        replay["records"].pop()
        replay["independent_prospective_time_verified"]=True
        with self.assertRaisesRegex(ValueError,"retrospective"):
            execute(replay,obs,meta,asof)

    def test_refuse_tamper_and_wrong_metadata(self):
        replay,obs,meta=fixture()
        asof=datetime(2026,12,21,20,tzinfo=timezone.utc)
        raw=json.dumps(replay).encode()
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            r.diagnostic(raw,"0"*64,b"[]",r.digest(b"[]"),b"[]",r.digest(b"[]"),asof)
        meta[0]["unitat"]="K"
        with self.assertRaisesRegex(ValueError,"metadata"):
            execute(replay,obs,meta,asof)
