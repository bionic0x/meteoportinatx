import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h11_layer_enthalpy import advance, diagnose, replay
from geo05_grandvalira_liquid_retention import CI, LF


class LayerEnthalpy(unittest.TestCase):
    def layer(self,e=0.,m=20.,d=.1,k=.2):
        return {"mass_kg_m2":m,"depth_m":d,"conductivity_w_m_k":k,"enthalpy_j_m2":e}

    def test_exact_melt(self):
        r=advance([self.layer(-20*CI)],surface_flux_w_m2=(20*CI+LF)/300,
                  ground_flux_w_m2=0.,dt_seconds=300)
        self.assertAlmostEqual(r["diagnostics"][0]["temperature_c"],0.)
        self.assertAlmostEqual(r["diagnostics"][0]["liquid_kg_m2"],1.)
        self.assertAlmostEqual(r["melt_kg_m2"],1.)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.)

    def test_exact_refreeze_and_cooling(self):
        r=advance([self.layer(LF)],surface_flux_w_m2=-(LF+20*CI)/300,
                  ground_flux_w_m2=0.,dt_seconds=300)
        self.assertAlmostEqual(r["diagnostics"][0]["temperature_c"],-1.)
        self.assertAlmostEqual(r["refreeze_kg_m2"],1.)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0.)

    def test_internal_exchange_and_conservation(self):
        a=[self.layer(-20*CI*10),self.layer(LF)]
        r=advance(a,surface_flux_w_m2=0.,ground_flux_w_m2=0.,dt_seconds=300)
        self.assertLess(r["interface_flux_w_m2"][0],0.)
        self.assertGreater(r["refreeze_kg_m2"],0.)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.)
        self.assertEqual(a[1]["enthalpy_j_m2"],LF)

    def test_explicit_limit(self):
        r=advance([self.layer(),self.layer()],surface_flux_w_m2=0.,
                  ground_flux_w_m2=0.,dt_seconds=1e9)
        self.assertEqual(r["status"],"UNKNOWN_TIMESTEP_LIMIT")
        self.assertEqual(r["advanced_seconds"],0)

    def test_complete_melt_rejected(self):
        r=advance([self.layer()],surface_flux_w_m2=20*LF/300,
                  ground_flux_w_m2=0.,dt_seconds=300)
        self.assertEqual(r["status"],"UNKNOWN_OUTSIDE_PHASE_DOMAIN")
        self.assertIsNone(r["layers"])

    def test_volume_on_refreeze(self):
        a=self.layer(10*LF,m=20.,d=10/917+10/1000+1e-6)
        diagnose(a)
        r=advance([a],surface_flux_w_m2=-10*LF/300,
                  ground_flux_w_m2=0.,dt_seconds=300)
        self.assertEqual(r["status"],"UNKNOWN_OUTSIDE_PHASE_DOMAIN")

    def test_cycle(self):
        runs=replay()["runs"]
        self.assertEqual(len(runs),3)
        self.assertTrue(all(x["melt_kg_m2"]>0 and x["refreeze_kg_m2"]>0 for x in runs))
        self.assertTrue(all(abs(x["energy_residual_j_m2"])<1e-5 for x in runs))
