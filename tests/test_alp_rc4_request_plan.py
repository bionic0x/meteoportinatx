import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_rc4_request_plan as p


class RequestPlanTests(unittest.TestCase):
    def test_exact_scopes_and_caps(self):
        for scope,cap,profiles,metadata in (("regional",10,6,4),
                                           ("regional-gfs",15,9,6),
                                           ("unified",23,15,8)):
            with self.subTest(scope=scope), patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
                out=p.plan(scope,budget=cap)
                self.assertEqual(len(out["requests"]),cap)
                self.assertEqual(out["profile_attempts"],profiles)
                self.assertEqual(out["metadata_attempts"],metadata)
                self.assertFalse(out["network_enabled"])
                self.assertFalse(out["acquisition_authorized"])
                self.assertEqual(out["plan_sha256"],p.plan(scope,budget=cap)["plan_sha256"])

    def test_expanded_scope_requires_explicit_budget(self):
        for scope,budget in (("unified",10),("regional-gfs",10),("regional",23),("unified",True),("unknown",10)):
            with self.subTest(scope=scope,budget=budget), self.assertRaises(ValueError):
                p.plan(scope,budget=budget)

    def test_unified_matrix_unique_and_same_payload(self):
        r=p.plan("unified",budget=23)["requests"]
        profiles=[x for x in r if x["kind"]=="profile"]
        self.assertEqual(len({(x["model"],x["latitude"],x["longitude"]) for x in profiles}),15)
        self.assertEqual({x["station_id"] for x in profiles if x["model"]=="meteofrance_arome_france"},{"DP","Z3","Z9"})
        for model in ("ecmwf_ifs025","ncep_gfs025","icon_eu"):
            self.assertEqual({x["station_id"] for x in profiles if x["model"]==model},{"DP","Z3","Z9","ZD"})
        for x in profiles:
            self.assertEqual(x["evaluation_height_m"],x["station_ground_elevation_m"]+2)
            self.assertEqual(x["elevation"],"nan")
            self.assertEqual(x["timezone"],"UTC")
            self.assertTrue(set(p.WIND_FIELDS)<=set(x["fields"]))
            self.assertEqual(len(x["fields"]),len(set(x["fields"])))
        for model in {x["model"] for x in r}:
            kinds=[x["kind"] for x in r if x["model"]==model]
            self.assertEqual(kinds[0],"metadata_before")
            self.assertEqual(kinds[-1],"metadata_after")
            self.assertTrue(all(k=="profile" for k in kinds[1:-1]))
