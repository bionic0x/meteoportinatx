import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_memory_remap import remap_accepted,moments
from alp_surface_energy import LF


class MemoryRemapTests(unittest.TestCase):
    def config(self):
        return {"accepted":True,"max_layers":4,"min_depth_m":.025,
                "split_indicator":1.,"merge_indicator":.1}

    def fixture(self):
        x=[{"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":5*LF,"conductivity_w_m_k":.2},
           {"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-420000.,"conductivity_w_m_k":.2}]
        m=[{"ssa_m2_kg":40.,"previous_se":.2,"wetting_weight":.6},
           {"ssa_m2_kg":20.,"previous_se":0.,"wetting_weight":0.}]
        return x,m

    def test_surface_area_and_split_merge_roundtrip(self):
        x,m=self.fixture()
        old=copy.deepcopy((x,m))
        self.assertAlmostEqual(moments(x,m)["ssa_m2_kg"],45*40+50*20)
        r=remap_accepted(x,[(0,),(1,)],m,**self.config())
        self.assertEqual(r["event"]["kind"],"SPLIT_GRADIENT_CELL")
        self.assertEqual((x,m),old)
        self.assertEqual(r["memory"][:2],[m[0],m[0]])
        self.assertIsNot(r["memory"][0],r["memory"][1])
        self.assertLessEqual(max(abs(v) for v in r["memory_closure"].values()),1e-10)
        q=remap_accepted(r["layers"][:2],r["lineage"][:2],r["memory"][:2],**self.config())
        self.assertEqual(q["event"]["kind"],"MERGE_HOMOGENEOUS_SIBLINGS")
        self.assertEqual(q["layers"],x[:1])
        self.assertEqual(q["memory"],m[:1])
        self.assertFalse(q["runtime_coupled"])

    def test_distinct_hydraulic_history_is_not_averaged(self):
        x,m=self.fixture()
        r=remap_accepted(x,[(0,),(1,)],m,**self.config())
        for field in ("previous_se","wetting_weight","ssa_m2_kg"):
            h=copy.deepcopy(r["memory"][:2]);h[1][field]*=.5
            q=remap_accepted(r["layers"][:2],r["lineage"][:2],h,**self.config())
            self.assertEqual(q["event"]["kind"],"MERGE_BLOCKED_DISTINCT_MEMORY")
            self.assertEqual(q["memory"],h)
            self.assertEqual(q["layers"],r["layers"][:2])

    def test_reject_invalid_or_unaccepted(self):
        x,m=self.fixture()
        for value in (True,float("nan"),-1.):
            bad=copy.deepcopy(m);bad[0]["ssa_m2_kg"]=value
            with self.assertRaises(ValueError):
                remap_accepted(x,[(0,),(1,)],bad,**self.config())
        with self.assertRaises(ValueError):
            remap_accepted(x,[(0,),(1,)],m,**dict(self.config(),accepted=False))


if __name__=="__main__":
    unittest.main()
