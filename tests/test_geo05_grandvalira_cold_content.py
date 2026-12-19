import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_cold_content import advance, CI, LF, simulate


class ColdContentTests(unittest.TestCase):
    def test_warming_then_melt(self):
        m,t,dm,melt,heat,adv=advance(10.,-1.,100.,0.,210.)
        self.assertAlmostEqual(m,10.)
        self.assertAlmostEqual(t,0.)
        self.assertAlmostEqual(melt,0.)
        m,t,dm,melt,heat,adv=advance(m,t,100.,0.,334.)
        self.assertAlmostEqual(melt,.1)
        self.assertAlmostEqual(m,9.9)
        self.assertAlmostEqual(t,0.)

    def test_deposition_and_sublimation_enthalpy(self):
        for rate in (-.001,.001):
            m,t,dm,melt,heat,adv=advance(10.,-5.,0.,rate,100.)
            self.assertAlmostEqual(m,10.+dm)
            self.assertAlmostEqual(t,-5.)
            self.assertAlmostEqual(m*CI*t-10*CI*(-5)-heat-adv+LF*melt,0.)

    def test_reject_depletion_and_invalid_state(self):
        for args in ((1.,-5.,0.,-.1,10.),(1.,0.,LF,0.,1.),
                     (1.,1.,0.,0.,1.),(1.,-5.,0.,0.,0.)):
            with self.assertRaises(ValueError):
                advance(*args)

    def test_conservation_with_cold_forcing(self):
        w=[(-5.,-6.,800.,2.,2.)]*4
        a={"shortwave_mean":0.,"sky":1.,"longwave_grid_mean":250.}
        r=simulate(a,w,25.,-5.,0.,300)
        self.assertLessEqual(r["final_temp_c"],0.)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0.,places=10)
        self.assertAlmostEqual(r["energy_residual_j_m2"],0.,places=6)


class DurableIntervalReplayGuard(unittest.TestCase):
    def test_exact_private_restore_only_on_main(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/geo05-grandvalira-cold-content.yml"
        text = path.read_text()
        contract, replay = text.split("\n  replay:", 1)
        self.assertNotIn("secrets.", contract)
        self.assertNotIn("actions/artifacts/", text)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'", replay)
        self.assertIn("github.ref == 'refs/heads/main'", replay)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", replay)
        for artifact_id in (17302904226, 17238009090, 17309782276):
            self.assertIn(f"--restore {artifact_id} --out", replay)
