import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_station_multiscale as m


class MultiScaleTests(unittest.TestCase):
    def test_constant_surface_all_scales_and_sx(self):
        z = [[1000.]*m.SIZE for _ in range(m.SIZE)]
        x = (m.HALF+.5)*m.dem.PIXEL
        y = -(m.HALF+.5)*m.dem.PIXEL
        result = m.describe(z, 0, 0, x, y)
        self.assertEqual(list(result["tpi_m"].values()), [0.]*5)
        self.assertEqual(list(result["sx_deg"].values()), [0.]*4)
        self.assertFalse(result["approved_for_m2"])

    def test_missing_outer_support_not_imputed(self):
        z = [[1000.]*m.SIZE for _ in range(m.SIZE)]
        z[0][0] = float("nan")
        self.assertEqual(m.tpi(z, 1000), 0.)
        self.assertIsNone(m.tpi(z, 5000))
        with self.assertRaises(ValueError):
            m.tpi(z, 123)

    def test_negative_center_and_window_scale(self):
        z = [[1100.]*m.SIZE for _ in range(m.SIZE)]
        z[m.HALF][m.HALF] = 1000.
        self.assertAlmostEqual(m.tpi(z, 1000), -100+100/67**2)
        self.assertLess(m.tpi(z, 5000), m.tpi(z, 250))
