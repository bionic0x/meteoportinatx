import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_opening import assess,build

NOW="2026-12-05T14:00:00+00:00"
RULE={"min_depth_cm":30}


class TestAlpOpening(unittest.TestCase):
    def row(self):
        return {"geometry_reviewed":True,"segment_inventory_complete":True,
                "segments":[{"id":"a","depth_cm":40,"valid_at":NOW,"basis":"measured"},
                            {"id":"b","depth_cm":35,"valid_at":NOW,"basis":"scenario_total_pack"}]}

    def test_minimum_not_average(self):
        row=self.row()
        row["segments"][1]["depth_cm"]=10
        self.assertEqual(assess(row,RULE,NOW)["physical_diagnostic"],"threshold_not_met")

    def test_positive_not_open(self):
        r=assess(self.row(),RULE,NOW)
        self.assertEqual(r["physical_diagnostic"],"threshold_met")
        self.assertIsNone(r["official_open_state"])
        self.assertIsNone(r["opening_probability"])
        self.assertFalse(r["authorized_route"])

    def test_missing(self):
        row=self.row()
        row["segments"][0]["depth_cm"]=None
        self.assertEqual(assess(row,RULE,NOW)["physical_diagnostic"],"unknown")

    def test_stale(self):
        row=self.row()
        row["segments"][0]["valid_at"]="2026-12-04T14:00:00+00:00"
        self.assertEqual(assess(row,RULE,NOW)["physical_diagnostic"],"unknown")

    def test_no_geometry(self):
        row=self.row()
        row["geometry_reviewed"]=False
        self.assertEqual(assess(row,RULE,NOW)["physical_diagnostic"],"unknown")

    def test_replay_never_converts_water_to_depth(self):
        topo={"schema":"alp-topology-candidates/1","ways":[{"osm_id":"way/1","name":"A","domains":["masella"]}]}
        snow={"schema":"alp-snowmaking/1","forecast_issued_at":"2026-12-01T15:09+00:00",
              "scenarios":{"central":[{"piste_osm_id":"way/1","guns":3,"known_hours_water_m3":100,
                                       "missing_gun_hours":2,"full_horizon_water_m3":None}]}}
        r=build(topo,snow,NOW,RULE)
        self.assertEqual(r["counts"],{"unknown":1})
        self.assertIsNone(r["pistes"][0]["minimum_sample_depth_cm"])
        self.assertEqual(r["pistes"][0]["snowmaking_context"]["central"]["mapped_guns"],3)

    def test_invalid_rule(self):
        with self.assertRaises(ValueError):
            assess(self.row(),{"min_depth_cm":0},NOW)
