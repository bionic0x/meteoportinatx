import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h11_layer_enthalpy import advance, LF
from geo_obs_wfj_phase_boundary_remesh import recover_surface


class PhaseBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.layers=[{"depth_m":.013164246035471266,"mass_kg_m2":.0017587612286845667,
                      "enthalpy_j_m2":577.9336465165494,"conductivity_w_m_k":.25779211185491785},
                     {"depth_m":.015,"mass_kg_m2":5.227460446358147,
                      "enthalpy_j_m2":415.87826295727996,"conductivity_w_m_k":.25779211185491785},
                     {"depth_m":.025,"mass_kg_m2":8.362961022164635,
                      "enthalpy_j_m2":710.0960877029054,"conductivity_w_m_k":.25779211185491785}]
        self.kw={"surface_flux_w_m2":66.51334249732102,"ground_flux_w_m2":0.,
                 "dt_seconds":.16140813315858143}

    def test_exact_logged_surface_phase_boundary(self):
        old=copy.deepcopy(self.layers)
        legacy=advance(self.layers,**self.kw)
        self.assertEqual(legacy["status"],"UNKNOWN_OUTSIDE_PHASE_DOMAIN")
        self.assertNotIn("invalid_layers",legacy)
        failure=advance(self.layers,**self.kw,rejection_details=True)
        self.assertEqual([x["index"] for x in failure["invalid_layers"]],[0])
        self.assertGreaterEqual(failure["invalid_layers"][0]["state"]["enthalpy_j_m2"],
                                LF*failure["invalid_layers"][0]["state"]["mass_kg_m2"])
        out,event=recover_surface(self.layers,failure)
        self.assertEqual(self.layers,old)
        self.assertEqual(len(out),len(old)-1)
        self.assertFalse(event["rejected_step_consumed"])
        self.assertLessEqual(max(abs(x) for x in event["closure"].values()),1e-7)
        retry=advance(out,**self.kw)
        self.assertEqual(retry["status"],"CONDITIONAL_PHASE_EQUILIBRIUM")

    def test_reject_other_phase_failure_and_tagged_state(self):
        failure=advance(self.layers,**self.kw,rejection_details=True)
        other=copy.deepcopy(failure)
        other["invalid_layers"][0]["index"]=1
        self.assertIsNone(recover_surface(self.layers,other))
        tagged=copy.deepcopy(self.layers)
        tagged[0]["ice_tag_kg_m2"]=0.
        self.assertIsNone(recover_surface(tagged,failure))
        self.assertIsNone(recover_surface(self.layers[:1],failure))


if __name__=="__main__":
    unittest.main()
