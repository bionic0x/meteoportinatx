import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_cadi_energy_closure import LABELS, paired, flux, residual


class ClosureTests(unittest.TestCase):
    def test_bulk_equilibrium_and_scaling(self):
        self.assertEqual(flux(0,100,3,800,.002),(0.,0.))
        a=flux(5,80,3,800,.001)
        b=flux(5,80,3,800,.004)
        for x,y in zip(a,b):
            self.assertAlmostEqual(4*x,y)

    def test_residual_sign_and_ground(self):
        d=residual(2952280.,2014477.964948342,0.)
        self.assertAlmostEqual(d["unresolved_mean_w_m2"],21.708380441010604)
        self.assertAlmostEqual(d["required_lw_down_w_m2_if_other_terms_zero"],337.5854793119264)
        self.assertAlmostEqual(residual(2952280.,2014477.964948342,10.)["unresolved_mean_w_m2"],11.708380441010604)
        self.assertLess(residual(1.,2.)["unresolved_mean_w_m2"],0.)

    def test_paired_exact_support(self):
        rows=[{"codi_estacio":"Z9","codi_base":"SH","codi_estat":"V","data_lectura":t.isoformat(),"codi_variable":"30","valor_lectura":"3"} for t in LABELS]
        self.assertEqual(len(paired(rows,("30",))),24)
        with self.assertRaises(ValueError):
            paired(rows[:-1],("30",))
        with self.assertRaises(ValueError):
            paired(rows+[rows[0]],("30",))
