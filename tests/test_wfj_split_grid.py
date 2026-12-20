import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_split_grid import CASES, Exchange


class SplitTest(unittest.TestCase):
    def setUp(self):
        self.col = [dict(depth_m=.2, mass_kg_m2=50., enthalpy_j_m2=-105000.,
                         conductivity_w_m_k=.2) for _ in range(17)]

    def test_roundtrip(self):
        for t, h in CASES.values():
            ex = Exchange(t, h)
            cols = [ex.project(self.col, 1, t) for _ in range(2)]
            mid = ex(cols, True)
            self.assertEqual(len(mid[0]), 17*h)
            self.assertEqual(len(ex(mid, False)[0]), 17*t)
            self.assertEqual(ex.phase_abs, 0.)

    def test_phase(self):
        ex = Exchange(2, 1)
        col = ex.project(self.col, 1, 2)
        col[0]["enthalpy_j_m2"] = 10000.
        ex.project(col, 2, 1)
        self.assertGreater(ex.phase_abs, .01)

    def test_geometry(self):
        with self.assertRaises(ValueError):
            Exchange(1, 2).project(self.col[:-1], 1, 2)


if __name__ == "__main__":
    unittest.main()
