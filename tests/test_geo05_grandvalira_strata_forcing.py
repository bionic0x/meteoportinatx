import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_strata_forcing import select, sample, empty, candidate_coverage


class Pilot(unittest.TestCase):
    def test_selection_deduplicates_roles(self):
        strata={"candidate_count":2,"strata":[{"pilot_all":"a","pilot_controlled":"a",
                   "lower_m":2200,"aspect":"N"}]}
        x=select(strata,[{"osm_id":"a"},{"osm_id":"b"}])
        self.assertEqual(list(x),["a"])
        self.assertEqual(len(x["a"]["pilot_roles"]),2)
        with self.assertRaises(ValueError):
            select(strata,[{"osm_id":"b"},{"osm_id":"c"}])

    def test_missing_vertical_does_not_erase_solar(self):
        asset={"z_m":2200,"lat":42.5,"lon":2.,"slope":0.,"aspect":0.}
        x=sample(asset,[],None,None,0.,datetime(2026,12,19,0,tzinfo=timezone.utc))
        self.assertIsNone(x["tw_profile_c"])
        self.assertEqual(x["vertical_qc"],"no_anchored_column")
        self.assertEqual(x["slope_solar_hypothesis_w_m2"],0.)
        self.assertFalse(x["joint_supported"])

    def test_unknown_not_zero(self):
        x=empty("missing_response_or_hour")
        self.assertIsNone(x["ghi_w_m2"])
        self.assertIsNone(x["tw_profile_c"])
        self.assertFalse(x["joint_supported"])

    def test_candidate_coverage_keeps_missing_distinct(self):
        times=[datetime(2026,12,19,h,tzinfo=timezone.utc) for h in (0,1)]
        selected={"a":{"pilot_roles":[]},"b":{"pilot_roles":[]}}
        rows=[dict(empty("missing_response_or_hour"),osm_id=i,time_utc=t.isoformat())
              for i in selected for t in times]
        rows[0].update(tw_profile_c=-3.,vertical_qc="OK",
                       wind10_ms=2.,wind_direction_deg=0.,ghi_w_m2=0.)
        x=candidate_coverage(rows,selected,times)
        self.assertEqual(x["a"]["known_tw"],1)
        self.assertEqual(x["a"]["cold_samples"]["-2"]["profile_known_cold"],1)
        self.assertEqual(x["a"]["cold_samples"]["-4"]["profile_known_cold"],0)
        self.assertEqual(x["a"]["cold_samples"]["-2"]["profile_unknown"],1)
        self.assertEqual(x["a"]["known_ghi"],1)
        self.assertIsNone(x["b"]["cold_samples"]["-2"]["profile_known_cold"])
        self.assertFalse(x["a"]["complete_joint_support"])
        with self.assertRaises(ValueError):
            candidate_coverage(rows[:-1]+[rows[0]],selected,times)
