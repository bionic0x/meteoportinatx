import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_h11_hysteresis_ssa import update
from alp_surface_energy import LF


class HysteresisSSATests(unittest.TestCase):
    def layer(self,liq):
        return {"mass_kg_m2":60.+liq,"depth_m":.2,"enthalpy_j_m2":LF*liq,
                "conductivity_w_m_k":.2}

    def params(self):
        return {"alpha_wet":20.,"alpha_dry":10.,"n":2.,"theta_r":.02,
                "ssa_floor":5.,"tau_dry_s":864000.,"tau_wet_s":86400.,"lwc_scale":.05}

    def test_scanning_and_no_state_mutation(self):
        memory={"ssa_m2_kg":40.,"previous_se":0.,"wetting_weight":0.}
        layer=self.layer(15.);old=copy.deepcopy((memory,layer))
        wet=update(memory,layer,60.,**self.params())
        self.assertEqual(wet["branch"],"WETTING")
        self.assertEqual((memory,layer),old)
        self.assertFalse(wet["flux_applied"])
        same=update(wet["memory"],layer,60.,**self.params())
        self.assertEqual(same["head_m"],wet["head_m"])
        dry=update(same["memory"],self.layer(5.),60.,**self.params())
        self.assertEqual(dry["branch"],"DRYING")
        self.assertLess(dry["memory"]["wetting_weight"],wet["memory"]["wetting_weight"])
        self.assertLess(dry["memory"]["ssa_m2_kg"],40.)

    def test_dry_singularity_and_parameter_rejection(self):
        memory={"ssa_m2_kg":40.,"previous_se":0.,"wetting_weight":0.}
        dry=update(memory,self.layer(0.),60.,**self.params())
        self.assertIsNone(dry["head_m"])
        self.assertEqual(dry["k_m_s"],0.)
        with self.assertRaises(ValueError):
            update(memory,self.layer(0.),60.,**dict(self.params(),tau_wet_s=0.))


if __name__=="__main__":
    unittest.main()
