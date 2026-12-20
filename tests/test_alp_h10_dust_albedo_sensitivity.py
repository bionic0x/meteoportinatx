import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_dust_albedo_sensitivity import build


class DustAlbedo(unittest.TestCase):
    def forcing(self,sw):
        a=(-5.,-5.,800.,0.,0.)
        rad=[(sw,250.)]*24
        atm={h:a for h in range(0,73,3)}
        intervals=[{"start_h":i*3,"end_h":i*3+3,"snow_mm":.25,"non_snow_mm":.05} for i in range(24)]
        return rad,atm,{str(i):{"intervals":intervals} for i in range(9)}

    def test_matched_matrix_darkness(self):
        r,a,c=self.forcing(0.)
        d=build(r,a,c,albedos=(.8,.6),caps=(.02,),dts=(300,))
        self.assertEqual((d["complete_trials"],d["reference_trials"],d["perturbed_trials"]),(36,18,18))
        for v in d["trials"]:
            self.assertEqual(v["extra_absorbed_shortwave_j_m2"],0.)
            self.assertTrue(all(x==0 for x in v["delta_vs_matched_reference"].values()))
        self.assertIsNone(d["actual_dust_mass_mg_m2"])
        self.assertIsNone(d["optical_law"])

    def test_shortwave_and_contrast_closure(self):
        r,a,c=self.forcing(40.)
        d=build(r,a,c,albedos=(.8,.6),caps=(.02,),dts=(300,))
        for v in d["trials"]:
            self.assertAlmostEqual(v["extra_absorbed_shortwave_j_m2"],(0.8-v["albedo"])*40*72*3600)
            self.assertLessEqual(abs(v["mass_contrast_residual_mm"]),2e-7)
            self.assertAlmostEqual(v["natural_mass_mm"],6.)

    def test_reject_invalid_support_and_missing_reference(self):
        r,a,c=self.forcing(0.)
        for albedos in ((.6,),(.8,.8),(.8,-.1)):
            with self.assertRaises(ValueError):
                build(r,a,c,albedos=albedos,caps=(.02,),dts=(300,))
        r[0]=(-1.,250.)
        with self.assertRaises(ValueError):
            build(r,a,c,albedos=(.8,),caps=(.02,),dts=(300,))
