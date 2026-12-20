import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_adaptive_mesh import adapt_initial


class AdaptiveMeshTests(unittest.TestCase):
    def fixture(self):
        return [{"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-105000.,"conductivity_w_m_k":.2},
                {"depth_m":.1,"mass_kg_m2":25.,"enthalpy_j_m2":-210000.,"conductivity_w_m_k":.3}]

    def test_conservative_deterministic(self):
        layers=self.fixture();old=copy.deepcopy(layers)
        a,report=adapt_initial(layers,7)
        self.assertEqual(len(a),7)
        self.assertEqual(sum(report["counts"]),7)
        self.assertEqual(layers,old)
        self.assertEqual((a,report),adapt_initial(layers,7))
        self.assertLessEqual(max(abs(v) for v in report["closure"].values()),1e-7)

    def test_unsupported_tags_and_budget(self):
        layers=self.fixture()
        for target in (0,17,3.5,True):
            with self.assertRaises(ValueError):
                adapt_initial(layers,target)
        layers[0]["ice_tag_kg_m2"]=0.
        with self.assertRaises(ValueError):
            adapt_initial(layers,7)


if __name__=="__main__":
    unittest.main()
