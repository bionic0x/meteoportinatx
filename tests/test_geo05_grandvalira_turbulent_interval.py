import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_turbulent_interval import turbulent, average, radiative, LS, SIGMA


class TurbulentTests(unittest.TestCase):
    def test_equilibrium_at_zero_and_calm(self):
        self.assertEqual(turbulent(0,0,800,2,0,.002),(0.,0.,0.))
        self.assertEqual(turbulent(-4,-5,800,0,-10,.002),(0.,0.,0.))

    def test_sign_and_mass_conservation(self):
        h,le,m=turbulent(-4,-5,800,2,-10,.002)
        self.assertGreater(h,0)
        self.assertGreater(m,0)
        self.assertAlmostEqual(le,LS*m)
        h,le,m=turbulent(-4,-5,800,2,0,.002)
        self.assertLess(h,0)
        self.assertLess(le,0)

    def test_trapezoid_and_scaling(self):
        self.assertEqual(average([0,2,4,6]),3)
        with self.assertRaises(ValueError):
            average([0,1,None,3])
        a=turbulent(-4,-5,800,2,-10,.001)
        b=turbulent(-4,-5,800,2,-10,.004)
        for x,y in zip(a,b):
            self.assertAlmostEqual(4*x,y)

    def test_radiative_equilibrium(self):
        self.assertAlmostEqual(radiative({"shortwave_mean":0,"sky":1,"longwave_grid_mean":SIGMA*263.15**4},-10),0)


class DurableIntervalReplayGuard(unittest.TestCase):
    def test_exact_private_restore_only_on_main(self):
        path = Path(__file__).resolve().parents[1] / ".github/workflows/geo05-grandvalira-turbulent-interval.yml"
        text = path.read_text()
        contract, replay = text.split("\n  replay:", 1)
        self.assertNotIn("secrets.", contract)
        self.assertNotIn("actions/artifacts/", text)
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'", replay)
        self.assertIn("github.ref == 'refs/heads/main'", replay)
        self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", replay)
        for artifact_id in (17302904226, 17238009090, 17309782276):
            self.assertIn(f"--restore {artifact_id} --out", replay)
