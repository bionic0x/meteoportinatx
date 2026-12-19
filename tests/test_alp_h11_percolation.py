import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h11_percolation import cascade, replay
from geo05_grandvalira_liquid_retention import CI, LF


class Cascade(unittest.TestCase):
    def layer(self,e=0.,m=20.,d=.1):
        return {"mass_kg_m2":m,"depth_m":d,"conductivity_w_m_k":.2,"enthalpy_j_m2":e}

    def test_exact_single_layer(self):
        r=cascade([self.layer(4*LF)],[.05])
        self.assertAlmostEqual(r["drain_kg_m2"],3/.95)
        self.assertAlmostEqual(r["diagnostics"][0]["liquid_kg_m2"],.05*r["layers"][0]["mass_kg_m2"])
        self.assertAlmostEqual(r["drain_enthalpy_j_m2"],r["drain_kg_m2"]*LF)

    def test_cold_receiver_refreezes(self):
        a=[self.layer(2*LF),self.layer(-2*LF,m=80.,d=.3)]
        r=cascade(a,[0.,0.])
        self.assertAlmostEqual(r["drain_kg_m2"],0.)
        self.assertAlmostEqual(r["refreeze_kg_m2"],2.)
        self.assertAlmostEqual(r["diagnostics"][1]["ice_kg_m2"],82.)
        self.assertAlmostEqual(r["layers"][1]["enthalpy_j_m2"],0.)
        self.assertEqual(a[0]["enthalpy_j_m2"],2*LF)

    def test_pore_overflow(self):
        a=self.layer(2*LF,m=20.,d=18/917+2/1000+1e-8)
        b=self.layer(0.,m=20.,d=20/917+.0005)
        r=cascade([a,b],[0.,.9])
        self.assertAlmostEqual(r["drain_kg_m2"],1.5)
        self.assertAlmostEqual(r["diagnostics"][1]["liquid_kg_m2"],.5)

    def test_ice_geometry_rejection_is_atomic(self):
        a=self.layer(2*LF)
        b=self.layer(-2*LF,m=80.,d=80/917+.0001)
        r=cascade([a,b],[0.,.05])
        self.assertEqual(r["status"],"UNKNOWN_ICE_VOLUME")
        self.assertIsNone(r["layers"])
        self.assertIsNone(r["drain_kg_m2"])
        self.assertEqual(a["enthalpy_j_m2"],2*LF)

    def test_dry_identity(self):
        a=[self.layer(-20*CI),self.layer(-40*CI)]
        r=cascade(a,[.02,.08])
        self.assertEqual(r["layers"],a)
        self.assertEqual(r["drain_kg_m2"],0.)

    def test_invalid_caps(self):
        with self.assertRaises(ValueError):
            cascade([self.layer()],[1.])
        with self.assertRaises(ValueError):
            cascade([self.layer()],[])

    def test_matrix(self):
        rows=replay()["trials"]
        self.assertEqual(len(rows),12)
        self.assertTrue(all(abs(x["mass_residual_kg_m2"])<1e-8 for x in rows))
        self.assertTrue(all(abs(x["energy_residual_j_m2"])<1e-5 for x in rows))
