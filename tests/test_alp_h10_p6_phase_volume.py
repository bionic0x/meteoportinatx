import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p6_phase_volume import geometry,build,ICE_DENSITY


class PhaseVolume(unittest.TestCase):
    def test_dry_both_hypotheses_identical(self):
        r=geometry(100.,100.,0.,250.)
        self.assertAlmostEqual(r["pore_fill"]["depth_m"],.4)
        self.assertEqual(r["pore_fill"],r["additive_liquid_volume"])
        self.assertAlmostEqual(r["pore_fill"]["bulk_density_kg_m3"],250.)
        self.assertIsNone(r["actual_depth_m"])
    def test_wet_filling_conserves_material_and_air_volume(self):
        r=geometry(100.,98.,2.,250.)
        self.assertAlmostEqual(r["minimum_material_depth_m"],98/917+2/1000)
        self.assertAlmostEqual(r["pore_fill"]["depth_m"],98/250)
        self.assertAlmostEqual(r["additive_liquid_volume"]["depth_m"],98/250+2/1000)
        for k in ("pore_fill","additive_liquid_volume"):
            s=r[k]
            self.assertAlmostEqual(s["depth_m"],r["minimum_material_depth_m"]+s["air_volume_m"])
            self.assertAlmostEqual(s["depth_m"]*s["bulk_density_kg_m3"],100.)
    def test_saturated_framework_rejects_fixed_pore_fill(self):
        r=geometry(100.,98.,2.,ICE_DENSITY)
        self.assertEqual(r["pore_fill"]["status"],"UNKNOWN_PORE_CAPACITY_EXCEEDED")
        self.assertIsNone(r["pore_fill"]["depth_m"])
        self.assertAlmostEqual(r["additive_liquid_volume"]["air_volume_m"],0.)
    def test_invalid_phases(self):
        for v in ((100,90,0,250),(100,101,-1,250),(100,100,0,918),
                  (100,0,100,250),(float("nan"),100,0,250)):
            with self.assertRaises(ValueError):
                geometry(*v)
    def test_invalid_receipt(self):
        with self.assertRaises(ValueError):
            build({})
