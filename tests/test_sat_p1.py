import unittest
from importlib.util import find_spec

if not all(find_spec(m) for m in ("h5py", "numpy")):
    raise unittest.SkipTest("Satellite dependencies")
import numpy as np
from scripts.sat03_motion import correct, track
from scripts.sat_snow import summarize, crop


class Satellite(unittest.TestCase):
    def test_motion(self):
        y, x = np.indices((65, 65))
        first = 270.0 - 45 * np.exp(-((y - 30) ** 2 + (x - 30) ** 2) / 24)
        second = np.roll(first, (2, 4), axis=(0, 1))
        self.assertAlmostEqual(track(first, second, 600)["cooling_k_10min"], 0)
        t = track(first, second - 3, 900)
        self.assertEqual((t["dx_px"], t["dy_px"], t["cooling_k_10min"]), (4, 2, -2))
        self.assertIsNone(track(first, second, 3600))
        self.assertIsNone(track(first, np.full_like(first, np.nan), 600))

    def test_parallax(self):
        self.assertAlmostEqual(correct(1.52, 39.11, 0)[1], 39.11)
        self.assertTrue(11 < (39.11 - correct(1.52, 39.11, 12)[1]) * 111 < 13)

    def test_snow(self):
        self.assertGreater(crop(3000)[2].sum(), 1000)
        r = summarize(
            np.array([0, 31, 20, 255, 90]),
            np.array([0, 0, 1, 1, 3]),
            np.ones(5, bool),
            np.array([80, 75, 150, 90, 90]),
        )
        self.assertEqual((r["valid"], r["snow"], r["albedo_median"]), (3, 2, 0.75))

    def test_small_roi_keeps_motion_context(self):
        y, x = np.indices((60, 60))
        before = 260.0 - 40 * np.exp(-((y - 30) ** 2 + (x - 30) ** 2) / 24)
        centers = (y == 30) & (x == 33)
        after = np.roll(before, 3, axis=1)
        after[5, 5] = 180
        self.assertEqual(track(before, after, 600, centers=centers)["dx_px"], 3)
