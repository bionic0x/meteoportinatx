import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_dynamic_mesh import adapt_accepted


class DynamicMeshTests(unittest.TestCase):
    def layer(self,e):
        return {"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":e,
                "conductivity_w_m_k":.2}

    def config(self):
        return {"accepted":True,"max_layers":4,"min_depth_m":.025,
                "split_indicator":1.,"merge_indicator":.1}

    def test_split_then_homogeneous_merge(self):
        x=[self.layer(-105000.),self.layer(-420000.)];ids=[(0,),(1,)]
        old=copy.deepcopy(x)
        r=adapt_accepted(x,ids,**self.config())
        self.assertEqual(x,old)
        self.assertEqual(r["event"]["kind"],"SPLIT_GRADIENT_CELL")
        self.assertEqual(len(r["layers"]),3)
        self.assertEqual(r["time_advanced_seconds"],0)
        self.assertFalse(r["runtime_coupled"])
        self.assertLessEqual(max(abs(v) for v in r["closure"].values()),1e-7)
        children=r["layers"][:2]
        q=adapt_accepted(children,r["lineage"][:2],**self.config())
        self.assertEqual(q["event"]["kind"],"MERGE_HOMOGENEOUS_SIBLINGS")
        self.assertEqual(q["layers"],old[:1])
        self.assertEqual(q["lineage"],[(0,)])

    def test_fail_closed_and_native_interfaces(self):
        x=[self.layer(-105000.),self.layer(-105000.)];ids=[(0,),(1,)]
        self.assertEqual(adapt_accepted(x,ids,**self.config())["event"]["kind"],"UNCHANGED")
        for changed in ({"accepted":False},{"max_layers":1},{"merge_indicator":1.}):
            with self.assertRaises(ValueError):
                adapt_accepted(x,ids,**dict(self.config(),**changed))
        with self.assertRaises(ValueError):
            adapt_accepted(x,[(0,),(0,1)],**self.config())
        x[0]["ssa_m2_kg"]=40.
        with self.assertRaises(ValueError):
            adapt_accepted(x,ids,**self.config())


if __name__=="__main__":
    unittest.main()
