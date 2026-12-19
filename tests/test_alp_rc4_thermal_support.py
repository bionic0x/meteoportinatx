import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_rc4_thermal_support import coverage, metrics


def row(hour, variants, obs=0, model="icon_eu", cycle="2026-12-19T09:00:00Z"):
    return {"model":model,"station":"DP","cycle_utc":cycle,
            "variable":"temperature_c","valid_from":f"2026-12-19T{hour:02d}:00:00Z",
            "valid_to":f"2026-12-19T{hour+1:02d}:00:00Z",
            "variants":variants,"observation":{"value":obs}}


class ThermalSupportTests(unittest.TestCase):
    def test_pairwise_and_complete_case_different_support(self):
        rows=[row(15,{"raw":10,"fixed":2}),row(16,{"raw":2,"fixed":4,"vertical":1})]
        c=coverage(rows)
        self.assertEqual(c["groups"][0]["raw_fixed"],2)
        self.assertEqual(c["groups"][0]["all_three"],1)
        m=metrics(rows)["groups"][0]
        self.assertEqual(m["raw_fixed_common"]["n_common"],2)
        self.assertEqual(m["raw_fixed_common"]["variants"]["raw"]["mae"],6)
        self.assertEqual(m["all_three_common"]["n_common"],1)
        self.assertEqual(m["all_three_common"]["variants"]["raw"]["mae"],2)
        self.assertEqual(m["all_three_common"]["variants"]["vertical"]["mae"],1)

    def test_missing_values_never_zero(self):
        r=row(15,{"raw":0,"fixed":None,"vertical":float("nan")})
        c=coverage([r])
        self.assertEqual(c["groups"][0]["raw_fixed"],0)
        m=metrics([r])["groups"][0]["all_three_common"]
        self.assertEqual(m["n_common"],0)
        self.assertIsNone(m["variants"]["vertical"]["mae"])

    def test_duplicate_forecast_and_shared_observation(self):
        a=row(15,{"raw":1,"fixed":2})
        b=row(15,{"raw":1,"fixed":2},model="ecmwf_ifs025")
        self.assertEqual(coverage([a,b])["unique_observation_targets"],1)
        self.assertEqual(metrics([a,b])["unique_observation_targets"],1)
        with self.assertRaises(ValueError):
            coverage([a,a])
        b["observation"]["value"]=1
        with self.assertRaises(ValueError):
            metrics([a,b])

    def test_tw_not_scored(self):
        a=row(15,{"raw":1})
        a["variable"]="wet_bulb_c"
        with self.assertRaises(ValueError):
            metrics([a])

    def test_invalid_lead_and_interval(self):
        with self.assertRaises(ValueError):
            coverage([row(15,{"raw":1},cycle="2026-12-19T16:00:00Z")])
        a=row(15,{"raw":1})
        a["valid_to"]="2026-12-19T17:00:00Z"
        with self.assertRaises(ValueError):
            coverage([a])
