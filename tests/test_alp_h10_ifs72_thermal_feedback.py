import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_ifs72_thermal_feedback import simulate, paired, ARCHIVES

class Feedback(unittest.TestCase):
    def test_cooling_feedback(self):
        fixed=simulate([(0,250)]*8,t0=0,albedo=.65,dt=300,feedback=False)
        dynamic=simulate([(0,250)]*8,t0=0,albedo=.65,dt=300,feedback=True)
        self.assertGreater(dynamic["snapshots"][-1]["bulk_temp_c"],fixed["snapshots"][-1]["bulk_temp_c"])
        self.assertAlmostEqual(dynamic["energy_residual_j_m2"],0,places=4)
        self.assertAlmostEqual(dynamic["mass_residual_kg_m2"],0)
    def test_convergence(self):
        a,b=[simulate([(0,250)]*8,t0=-5,albedo=.8,dt=d,feedback=True) for d in (300,120)]
        self.assertLess(abs(a["snapshots"][-1]["bulk_temp_c"]-b["snapshots"][-1]["bulk_temp_c"]),.1)
    def test_melt_refreeze(self):
        r=simulate([(500,320),(0,200)],t0=0,albedo=.65,dt=300,feedback=True)
        self.assertGreater(r["totals"]["melt_kg_m2"],0)
        self.assertGreater(r["totals"]["refreeze_kg_m2"],0)
    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            paired({"schema":"alp-ifs72-frozen-recovery/1","source_archives":ARCHIVES})
    def test_reject_step(self):
        with self.assertRaises(ValueError):
            simulate([(0,250)],t0=0,albedo=.65,dt=301,feedback=True)
