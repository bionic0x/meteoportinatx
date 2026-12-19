import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_glo30_reconstruct as r


class ReconstructionTests(unittest.TestCase):
    def test_grid_alignment_and_support(self):
        x = r.X0 + 101*r.PIXEL + 12
        y = r.Y0 - 120*r.PIXEL - 15
        west,north,row,col = r.window_origin(x,y)
        self.assertEqual((row,col),(120,101))
        self.assertEqual(west,r.X0+(101-r.HALF)*r.PIXEL)
        self.assertEqual(north,r.Y0-(120-r.HALF)*r.PIXEL)
        self.assertEqual(r.SIZE,67)

    def test_square_window_and_nodata(self):
        values = [[1100.]*r.SIZE for _ in range(r.SIZE)]
        values[r.HALF][r.HALF] = 1000.
        result = r.measure(values)
        self.assertAlmostEqual(result["tpi_1000m_m"], -100+100/r.SIZE**2)
        values[0][0] = float("nan")
        self.assertEqual(r.measure(values)["state"], "UNKNOWN")
        self.assertIsNone(r.measure(values)["tpi_1000m_m"])
        with self.assertRaises(ValueError):
            r.measure([[1100.]])
