import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_strata_forcing import select, sample, empty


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
