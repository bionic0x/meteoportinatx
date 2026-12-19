import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_pilot_shadow import shadow_row, summarize
from geo05_grandvalira_solar import solar_geometry, transpose
from alp_microclimate import utc


class PilotShadow(unittest.TestCase):
    def fixture(self):
        s={"lat":42.56,"lon":1.64,"slope":30.,"aspect":180.}
        t="2026-12-21T12:00:00+00:00"
        v=transpose(100.,s["slope"],solar_geometry(s["lat"],s["lon"],utc(t),s["slope"],s["aspect"]),.5,.8)
        row={"ghi_w_m2":100.,"time_utc":t,"slope_solar_hypothesis_w_m2":v,"joint_supported":True}
        hr={"5000":{"horizon_deg":[0.]*72},"10000":{"horizon_deg":[90.]*72}}
        return s,row,hr

    def test_matched_shadow(self):
        s,row,hr=self.fixture()
        x=shadow_row(s,row,hr)
        p=x["shadow_w_m2"]
        self.assertAlmostEqual(p["unshadowed"],p["5000_linear"])
        self.assertGreater(p["10000_linear"],0.)
        self.assertLess(p["10000_linear"],p["unshadowed"])
        self.assertTrue(x["shadow_joint_supported"])

    def test_unknown_preserved(self):
        s,row,hr=self.fixture()
        row.update(ghi_w_m2=None,slope_solar_hypothesis_w_m2=None,joint_supported=False)
        x=shadow_row(s,row,hr)
        self.assertIsNone(x["shadow_w_m2"])
        self.assertIsNone(summarize([x])["sample_energy_sum_mj_m2"])

    def test_joint_support_and_baseline_guard(self):
        s,row,hr=self.fixture()
        row["joint_supported"]=False
        x=shadow_row(s,row,hr)
        self.assertEqual(summarize([x])["known"],1)
        self.assertEqual(summarize([x],True)["known"],0)
        row["slope_solar_hypothesis_w_m2"]+=1
        with self.assertRaises(ArithmeticError):
            shadow_row(s,row,hr)
