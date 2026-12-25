import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy no instalado")
class Cruce(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import alice31_cruce_2d as m
        self.np, self.m = np, m

    def test_lago_en_reposo(self):
        np = self.np
        z = np.random.default_rng(0).uniform(0, 1, (20, 20))
        r = self.m.simular(z, 2, 0, np.zeros_like(z, bool), t_fin=60, h0=np.maximum(1.5 - z, 0))
        self.assertLess(np.abs(z + r["h"] - 1.5).max(), 1e-9)

    def test_calado_normal_de_manning(self):
        np = self.np
        z = np.tile(10 - 0.01 * 2 * np.arange(150), (5, 1))
        f = np.zeros_like(z, bool)
        f[:, 0] = True
        r = self.m.simular(z, 2, 10.0, f, n=0.05, t_fin=900, abiertos=("E",), pendiente=0.01)
        teorico = (0.05 * (10.0 / 10) / 0.01 ** 0.5) ** 0.6
        self.assertAlmostEqual(float(r["h"][2, 75]), teorico, delta=0.02 * teorico)
        self.assertAlmostEqual(r["serie"][-1][2], 10.0, delta=0.05)

    def test_vertedero_en_pared_gruesa(self):
        np = self.np
        z = np.zeros((4, 60))
        z[:, 25:35] = 2.0
        f = np.zeros_like(z, bool)
        f[:, 0] = True
        r = self.m.simular(z, 2, 1.6 * 8, f, n=0.02, t_fin=1500, abiertos=("E",))
        carga = float(r["h"][1, 20]) - 2.0
        self.assertAlmostEqual(carga, (1.6 / 1.705) ** (2 / 3), delta=0.1)

    def test_masa_y_llenado(self):
        np = self.np
        z = np.zeros((20, 20))
        z[:, 10] = 2.0
        f = np.zeros_like(z, bool)
        f[:, 0] = True
        r = self.m.simular(z, 1, 1.0, f, t_fin=300)
        self.assertLess(abs(r["error_masa_m3"]), 1e-6)
        self.assertAlmostEqual(float(r["h"][:, :10].mean()), 1.5, delta=0.01)
        self.assertEqual(float(r["h"][:, 11:].max()), 0)

    def test_abertura(self):
        np = self.np
        y, x = np.mgrid[:40, :40].astype(float)
        z = np.zeros_like(x)
        cerrado, muro, _, _ = self.m.barrera(z, x, y, (20, 20), (0, 1), 60, 4, 3)
        self.assertTrue((cerrado[muro] == 3).all())
        abierto = self.m.barrera(z, x, y, (20, 20), (0, 1), 60, 4, 3, abertura=8, s_abertura=0)[0]
        self.assertTrue(0 < (abierto == 3).sum() < muro.sum())

    def test_hueco_menor_que_la_malla_falla(self):
        with self.assertRaises(ValueError):
            self.m.cruce(self.np.zeros((2950, 2050)), (371450, 4330400), 1, 2, dx=2)

    def test_hueco_en_el_terreno_falla(self):
        np = self.np
        z = np.zeros((5, 5))
        z[2, 2] = np.nan
        with self.assertRaises(ValueError):
            self.m.simular(z, 1, 0, np.zeros_like(z, bool))


if __name__ == "__main__":
    unittest.main()
