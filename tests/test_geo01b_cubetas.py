"""GEO-01b: descriptores de cubeta sobre DEM sintéticos (sin rasterio)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo01b_cubetas as g  # noqa: E402


def bowl(n=21, rim=2000.0, floor=1200.0, spill=None):
    c = n // 2
    dem = [[floor + (rim - floor) * min(1.0, math.hypot(i - c, j - c) / c) for i in range(n)] for j in range(n)]
    if spill is not None:                 # collado de salida en el borde este
        for i in range(c, n):
            dem[c][i] = min(dem[c][i], spill)
    return dem


class Cubetas(unittest.TestCase):
    def test_closed_bowl_fills_to_rim_and_depth_is_positive(self):
        dem = bowl()
        f = g.priority_flood(dem)
        self.assertAlmostEqual(f[10][10], min(dem[0][10], dem[10][0], dem[10][20], dem[20][10]), places=6)
        self.assertGreater(g.depth_to_spill(dem, f)[10][10], 700)

    def test_spill_col_limits_depth(self):
        dem = bowl(spill=1500.0)
        self.assertAlmostEqual(g.depth_to_spill(dem)[10][10], 300.0, delta=1)   # rebosa por el collado

    def test_slope_point_is_not_a_basin(self):
        dem = [[1000 + 50 * i for i in range(15)] for _ in range(15)]           # ladera uniforme
        self.assertEqual(g.depth_to_spill(dem)[7][7], 0)
        self.assertEqual(g.height_above_floor(dem, 7, 0, 3), 0)
        self.assertEqual(g.height_above_floor(dem, 7, 7, 3), 150)

    def test_sky_view_factor_lower_in_the_bottom(self):
        dem = bowl(n=41)
        bottom = g.sky_view_factor(dem, 20, 20, 100, 2000)
        flat = g.sky_view_factor([[1000.0] * 41 for _ in range(41)], 20, 20, 100, 2000)
        self.assertEqual(flat, 1.0)
        self.assertLess(bottom, 0.95)

    def test_nodata_is_open_border_and_none(self):
        dem = bowl()
        dem[0][10] = None
        self.assertIsNone(g.depth_to_spill(dem)[0][10])
        d = g.describe_point(dem, 10, 10, 100)
        self.assertIsNotNone(d["profundidad_derrame_m"])


if __name__ == "__main__":
    unittest.main()
